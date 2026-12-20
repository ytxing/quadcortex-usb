"""Offline regression tests; fake transport tests do not establish USB support."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from qc_extended import (ExtendedQuadCortex, VerifiedTransport, P, catalog, encode_value,
                         factory_to_user, parameter_index, require_content)
from qc_mcp.transport import QCError
from qc_extended_build import build, inspect, prepare


def recipe():
    return {"name": "Multi Row Test", "scenes": list("ABCDEFGH"),
            "blocks": [{"row": 2, "column": 0, "model": "Gain", "params": {"LEVEL": {"raw": .5}},
                        "bypass": [False, True] * 4}],
            "routes": [{"row": 0, "input": 0, "output": 0},
                       {"row": 2, "input": 1, "output": 19}],
            "scene_parameters": [{"row": 2, "column": 0, "param": "PAN", "values": [0] * 8}]}


def preset_for(plan):
    p = P.message_class("Grid")().preset
    for r in range(4):
        ch = p.chains.add(row=r, in_portid=plan["routes"][r][0], out_portid=plan["routes"][r][1])
        bypass = p.bypass.add(row=r)
        for c in range(8):
            model = ch.models.add(column=c)
            bypass.colBypass.add(column=c).sceneBypass.add(bypass=False)
            if (r, c) not in plan["blocks"]:
                continue
            block = plan["blocks"][r, c]
            model.hash = block["id"]
            for i in range(len(catalog.lookup(model.hash)["params"])):
                param = model.params.add(index=i)
                kind, value = block["params"].get(i, ("float", .5))
                setattr(param.param_values.add(), {"float": "float_value", "text": "string_value",
                                                    "int": "int_value"}[kind], value)
            if block["bypass"] is not None:
                bp = bypass.colBypass[c]
                bp.sceneMode = True
                del bp.sceneBypass[:]
                for flag in block["bypass"]:
                    bp.sceneBypass.add(bypass=flag)
        if r in plan["splits"]:
            start, end = plan["splits"][r]
            ch.split_control_points.add(split=start, mix=end)
    for (r, c, i), values in plan["scene_params"].items():
        param = p.chains[r].models[c].params[i]
        param.scene_mode = True
        del param.param_values[:]
        for kind, value in values:
            setattr(param.param_values.add(), {"float": "float_value", "text": "string_value",
                                                "int": "int_value"}[kind], value)
    p.scene_labels.extend(plan["labels"])
    p.name = plan["name"]
    return p


class ExtendedTests(unittest.TestCase):
    def save_transport(self, corrupt=False, older=False, source_factory=False,
                       recalled_pointer=None, recalled_metadata=False):
        transport = object.__new__(VerifiedTransport)
        source = preset_for(prepare(recipe()))
        recalled = type(source)(); recalled.CopyFrom(source)
        recalled.name = "saved-test"
        if source_factory:
            source.author_name = "Neural DSP"
            source.author_id = "factory-id"
            source.tags.extend(["Guitar", "Clean"])
        if recalled_metadata:
            recalled.author_name = "local-user"
            recalled.author_id = "local-id"
            recalled.ClearField("tags")
        if corrupt:
            recalled.chains[2].models[0].params[0].param_values[0].float_value = .99
        transport.get_current_preset = Mock(return_value=source)
        pointer = {"folder_key": "factory" if source_factory else "folder",
                   "position": 38 if source_factory else 12,
                   "is_factory": source_factory}
        if recalled_pointer is None:
            recalled_pointer = ({"folder_key": "user-folder", "position": 255,
                                 "is_factory": False}
                                if source_factory else {})
        transport.require_setlist_position = Mock(return_value=pointer)
        transport.read_state = Mock(return_value=P.message_class("Scene")(selected_scene=3))
        record = {"name": "saved-test", "key": "key", "date_ms": 99 if older else 102}
        transport._read_save_folder = Mock(return_value={255: record})
        transport.recall_verified = Mock(return_value=(recalled, recalled_pointer))
        transport.confirm_scene = Mock()
        transport._test_source = source
        transport._test_recalled = recalled
        def upstream(*args, **kwargs):
            transport._confirmed_commit = (1, "folder", 255, "saved-test", "key", 100)
            raise QCError("save to slot 255 could not be verified")
        return transport, upstream

    def test_save_timestamp_finalize_requires_full_content(self):
        transport, upstream = self.save_transport()
        with patch("qc_extended.QuadCortex.save_verified", side_effect=upstream) as save, \
             patch("qc_mcp.transfer._stage_preset") as stage:
            result = transport.save_verified("saved-test", "folder", 255)
        self.assertTrue(result["content_recall_verified"])
        save.assert_called_once()
        stage.assert_called_once()
        self.assertEqual(transport.recall_verified.call_args_list[0].args, ("folder", 255))

    def test_save_timestamp_finalize_rejects_corrupt_content(self):
        transport, upstream = self.save_transport(corrupt=True)
        with patch("qc_extended.QuadCortex.save_verified", side_effect=upstream) as save, \
             patch("qc_mcp.transfer._stage_preset"), self.assertRaisesRegex(QCError, "differs"):
            transport.save_verified("saved-test", "folder", 255)
        save.assert_called_once()

    def test_save_timestamp_finalize_rejects_older_record(self):
        transport, upstream = self.save_transport(older=True)
        with patch("qc_extended.QuadCortex.save_verified", side_effect=upstream), \
             self.assertRaisesRegex(QCError, "could not be verified"):
            transport.save_verified("saved-test", "folder", 255)
        transport.recall_verified.assert_not_called()

    def test_save_timestamp_finalize_records_factory_user_metadata_changes(self):
        transport, upstream = self.save_transport(source_factory=True, recalled_metadata=True)
        with patch("qc_extended.QuadCortex.save_verified", side_effect=upstream), \
             patch("qc_mcp.transfer._stage_preset") as stage:
            result = transport.save_verified("saved-test", "folder", 255)
        self.assertTrue(result["content_recall_verified"])
        self.assertEqual(result["allowed_metadata_changes"], {
            "author_name": {"source": "Neural DSP", "saved": "local-user"},
            "author_id": {"source": "factory-id", "saved": "local-id"},
            "tags": {"source": ["Guitar", "Clean"], "saved": []},
        })
        self.assertEqual(transport.recall_verified.call_args_list[0].args, ("folder", 255))
        stage.assert_called_once()

    def test_save_timestamp_finalize_rejects_metadata_outside_factory_to_user(self):
        transport, upstream = self.save_transport(source_factory=False,
                                                  recalled_metadata=True)
        transport._test_source.author_name = "Neural DSP"
        transport._test_source.author_id = "factory-id"
        transport._test_source.tags.extend(["Guitar"])
        with patch("qc_extended.QuadCortex.save_verified", side_effect=upstream), \
             patch("qc_mcp.transfer._stage_preset"), \
             self.assertRaisesRegex(QCError, "author_id, author_name, tags"):
            transport.save_verified("saved-test", "folder", 255)

    def test_require_content_factory_metadata_allowance_is_narrow(self):
        source = preset_for(prepare(recipe()))
        source.name = "Factory Source"
        source.author_name = "Neural DSP"
        source.author_id = "factory-id"
        source.tags.extend(["Guitar", "Clean"])
        actual = type(source)()
        actual.CopyFrom(source)
        actual.author_name = "local-user"
        actual.author_id = "local-id"
        actual.ClearField("tags")
        self.assertEqual(require_content(source, actual, saved=True,
                                         allow_factory_save_metadata=True), {
            "allowed_metadata_changes": {
                "author_name": {"source": "Neural DSP", "saved": "local-user"},
                "author_id": {"source": "factory-id", "saved": "local-id"},
                "tags": {"source": ["Guitar", "Clean"], "saved": []},
            }})
        with self.assertRaisesRegex(QCError, "author_id, author_name, tags"):
            require_content(source, actual, saved=True)
        invalid = []
        changed = type(actual)(); changed.CopyFrom(actual)
        changed.tags.append("kept")
        invalid.append(changed)
        changed = type(actual)(); changed.CopyFrom(actual)
        changed.author_name = ""
        invalid.append(changed)
        changed = type(actual)(); changed.CopyFrom(actual)
        changed.volume = .01
        invalid.append(changed)
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(QCError):
                require_content(source, value, saved=True,
                                allow_factory_save_metadata=True)

    def test_factory_to_user_marker_requires_factory_source_and_user_destination(self):
        factory = {"folder_key": "factory", "position": 38, "is_factory": True}
        user = {"folder_key": "user", "position": 255, "is_factory": False}
        self.assertTrue(factory_to_user(factory, user))
        self.assertFalse(factory_to_user(factory, factory))
        self.assertFalse(factory_to_user(user, user))
        self.assertFalse(factory_to_user({"folder_key": "factory", "is_factory": True}, user))
        self.assertFalse(factory_to_user(factory, {"folder_key": "factory", "is_factory": False}))

    def test_require_content_staged_factory_allows_only_name_loss(self):
        source = preset_for(prepare(recipe()))
        source.name = "Unsaved Factory"
        staged = type(source)()
        staged.CopyFrom(source)
        staged.name = ""
        self.assertEqual(require_content(source, staged, staged_factory=True), {
            "staged_factory_name_lost": {"source": "Unsaved Factory", "staged": ""}})
        staged.date = "2030-01-01T00:00:00Z"
        with self.assertRaisesRegex(QCError, "date"):
            require_content(source, staged, staged_factory=True)

    def test_restore_preserves_unsaved_content(self):
        source = preset_for(prepare(recipe()))
        stored = type(source)(); stored.CopyFrom(source)
        stored.chains[2].models[0].params[0].param_values[0].float_value = .9
        transport = Mock()
        transport.get_current_preset.side_effect = [stored, source]
        transport.get_setlist_position.return_value = {"folder_key": "folder", "position": 12,
                                                           "is_factory": False}
        transport._read_save_folder.return_value = {12: {"name": source.name}}
        transport.recall_verified.return_value = (stored, {})
        qc = ExtendedQuadCortex(transport)
        qc.scene = Mock(return_value=3)
        with patch("qc_mcp.transfer._stage_preset") as stage:
            qc.restore_working(source, 3)
        stage.assert_called_once_with(transport, source)
    def test_cab_inheritance_and_skew(self):
        self.assertEqual(len(catalog.lookup(12006)["params"]), 21)
        hits = catalog.find("Brit Plexi 100 Normal")
        model = next(m for m in hits if m["name"] == "Brit Plexi 100 Normal")
        index = parameter_index(model["id"], "OUTPUT")
        _, raw = encode_value(model["id"], index, 0)
        self.assertAlmostEqual(raw, .5, places=3)

    def test_reject_invalid_values(self):
        for value in [float("nan"), float("inf"), {"raw": -1}, {"raw": 2},
                      {"raw": .5, "int": 2}, {"int": True}, {"text": 1}, True]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                encode_value(12006, 0, value)

    def test_prepare_multirow_and_inspect(self):
        plan = prepare(recipe())
        p = preset_for(plan)
        self.assertEqual(inspect(p, plan), [])
        p.chains[2].out_portid = 0
        p.bypass[2].colBypass[0].sceneBypass[1].bypass = False
        p.chains[2].models[0].params[1].param_values[7].float_value = .9
        issues = inspect(p, plan)
        self.assertTrue(any("routing" in s for s in issues))
        self.assertTrue(any("bypass" in s for s in issues))
        self.assertTrue(any("scene parameter" in s for s in issues))
        p.default_scene = 2
        self.assertTrue(any("default scene" in s for s in inspect(p, plan)))

    def test_invalid_recipes_fail_preflight(self):
        variants = []
        r = recipe(); r["blocks"] *= 2; variants.append(r)
        r = recipe(); r["blocks"][0]["row"] = 4; variants.append(r)
        r = recipe(); r["blocks"][0]["bypass"] = [1] * 8; variants.append(r)
        r = recipe(); r["scene_parameters"][0]["values"] = [0]; variants.append(r)
        r = recipe(); r["routes"][0]["output"] = 99; variants.append(r)
        r = recipe(); r["splits"] = [{"row": 0, "start": 5, "end": 2}]; variants.append(r)
        r = recipe(); r["blocks"][0]["model"] = "Graphic-9"; variants.append(r)
        for r in variants:
            with self.subTest(recipe=r), self.assertRaises(ValueError):
                prepare(r)

    def test_capture_and_ir_recipes_resolve_typed_assets(self):
        base = recipe()
        base["scene_parameters"] = []
        base["blocks"][0] = {"row": 1, "column": 2, "asset": "capture", "key": "a" * 64,
                              "version": "v2", "bypass": [False] * 8}
        plan = prepare(base)
        self.assertEqual(plan["blocks"][1, 2]["id"], 14001)
        self.assertEqual(plan["blocks"][1, 2]["asset"]["version"], "v2")
        base["blocks"][0] = {"row": 1, "column": 2, "asset": "ir", "key": "CIR_test", "stereo": True}
        plan = prepare(base)
        self.assertEqual(plan["blocks"][1, 2]["id"], 29002)
        base["blocks"][0]["key"] = "not-an-ir"
        with self.assertRaisesRegex(ValueError, "CIR_"):
            prepare(base)

    def test_midi_source_layout(self):
        p = P.message_class("Grid")().preset
        p.name = "test"
        for _ in range(4):
            ch = p.chains.add()
            for _ in range(8): ch.models.add()
        for _ in range(12): p.midi_messages.add()
        for _ in range(120): p.midi_messages_general_v2.add()
        transport = Mock(firmware="4.2.0", protocol_version="4.2")
        transport.get_current_preset.return_value = p
        qc = ExtendedQuadCortex(transport)
        for source in [-1, 0, 7, 8, 9]:
            message = ({"kind": "cc_absolute", "channel": 1, "cc": 20, "minimum": 0, "maximum": 127}
                       if source >= 8 else
                       {"kind": "cc_absolute", "channel": 1, "cc": 20, "value": 0})
            qc.midi_out(source, 11, message)
            self.assertEqual(transport.edit_midi_slot.call_args.args[1], source)
        del p.midi_messages_general_v2[:]
        with self.assertRaisesRegex(QCError, "Invalid message"):
            qc.midi_out(0, 0, {})

    def test_public_package_and_data_catalog(self):
        import quadcortex
        from quadcortex import DeviceCatalog
        self.assertEqual(quadcortex.__version__, "0.1.0")
        self.assertGreater(len(DeviceCatalog.search("Plexi")), 1)
        official = DeviceCatalog.official_devices()
        self.assertGreater(len(official["records"]), 100)
        with self.assertRaises(ValueError): DeviceCatalog.model("Graphic-9")
        self.assertIn("params", DeviceCatalog.model(4002))
        with tempfile.TemporaryDirectory() as directory, patch("qc_catalog.DATA", Path(directory)):
            self.assertGreater(len(DeviceCatalog.official_devices()["records"]), 100)

    def test_power_sends_validated_general_settings_command(self):
        transport = Mock()
        transport.next_request_id.return_value = 77
        qc = ExtendedQuadCortex(transport)
        for action, value in {"shutdown": 0, "reboot": 1, "standby": 2, "wake_up": 3}.items():
            transport.send.reset_mock()
            result = qc.power(action)
            self.assertEqual(result["action"], action)
            self.assertEqual(result["power_option"], value)
            self.assertFalse(result["acknowledged"])
            transport.send.assert_called_once()
            command, message = transport.send.call_args.args
            self.assertEqual(command, "GeneralSettings")
            self.assertEqual(message.action, P.ACTION["UPDATE"])
            self.assertEqual(message.request_id, 77)
            self.assertEqual(int(message.power_option), value)
        transport.send.reset_mock()
        for bad in ["WAKE_UP", "sleep", "", None, 0, ["shutdown"]]:
            with self.subTest(action=bad), self.assertRaises(ValueError):
                qc.power(bad)
        transport.send.assert_not_called()

    def test_read_save_folder_is_public_and_validates_folder(self):
        transport = Mock()
        records = [{"index": i} for i in range(256)]
        transport._read_save_folder.return_value = records
        qc = ExtendedQuadCortex(transport)
        self.assertEqual(qc.read_save_folder("/media/p4/Presets/My Presets"), records)
        transport._read_save_folder.assert_called_once_with("/media/p4/Presets/My Presets")
        for bad in ["", None, 1]:
            with self.subTest(folder=bad), self.assertRaises(ValueError):
                qc.read_save_folder(bad)

    def test_list_directory_retries_truncated_stream_and_keeps_cache_on_bad_shape(self):
        def folder(files):
            return {"key": "f", "name": "My Presets", "is_factory": False, "is_downloads": False,
                    "is_user_default": False, "files": files}
        files = [{"index": i, "name": f"p{i}", "key": f"k{i}"} for i in range(4)]
        complete = {"presets": [folder(files)], "irs": [], "captures": []}
        truncated = {"presets": [folder(files[:1])], "irs": [], "captures": []}
        with tempfile.TemporaryDirectory() as directory, patch("qc_extended.DATA", Path(directory)):
            transport = Mock(device_id="dev")
            transport.list_directory.side_effect = [complete, truncated, complete]
            qc = ExtendedQuadCortex(transport)
            self.assertEqual(qc.list_directory(refresh=True), complete)
            self.assertEqual(qc.list_directory(refresh=True), complete)
            self.assertEqual(transport.list_directory.call_count, 3)
            self.assertEqual(transport.list_directory.call_args_list[2].kwargs, {"quiet_ms": 5000})
            self.assertEqual(qc.list_directory(), complete)
            transport.list_directory.side_effect = None
            transport.list_directory.return_value = {"presets": "broken"}
            with self.assertRaisesRegex(RuntimeError, "incomplete|missing|not an object"):
                qc.list_directory(refresh=True)
            self.assertEqual(qc.list_directory(), complete)

    def test_list_directory_recovers_from_corrupt_cache_and_accepts_real_changes(self):
        import hashlib

        def folder(files):
            return {"key": "f", "name": "My Presets", "is_factory": False, "is_downloads": False,
                    "is_user_default": False, "files": files}
        files = [{"index": i, "name": f"p{i}", "key": f"k{i}"} for i in range(4)]
        complete = {"presets": [folder(files)], "irs": [], "captures": []}
        deleted = {"presets": [folder(files[:3])], "irs": [], "captures": []}
        replaced = {"presets": [folder(files[:2] + [{"index": 3, "name": "new", "key": "k9"}])],
                    "irs": [], "captures": []}
        with tempfile.TemporaryDirectory() as directory, patch("qc_extended.DATA", Path(directory)):
            transport = Mock(device_id="dev")
            transport.list_directory.return_value = complete
            qc = ExtendedQuadCortex(transport)
            self.assertEqual(qc.list_directory(), complete)
            cache = Path(directory) / "directories" / (
                hashlib.sha256(b"dev").hexdigest()[:20] + ".json")
            for corrupt in ["{broken", "[]", '{"directory": {"presets": "broken"}}',
                            '{"directory": {"presets": [{"key": "f", "files": [1]}], "irs": [], "captures": []}}']:
                with self.subTest(corrupt=corrupt):
                    cache.write_text(corrupt, encoding="utf-8")
                    transport.list_directory.reset_mock()
                    transport.list_directory.return_value = complete
                    self.assertEqual(qc.list_directory(), complete)
                    transport.list_directory.assert_called_once_with()
            # A legitimate deletion still updates the cache after one wider-window check.
            transport.list_directory.reset_mock()
            transport.list_directory.side_effect = [deleted, deleted]
            with patch("qc_extended.time.sleep") as sleep:
                self.assertEqual(qc.list_directory(refresh=True), deleted)
            sleep.assert_called_once_with(0.5)
            transport.list_directory.assert_any_call(quiet_ms=5000)
            self.assertEqual(transport.list_directory.call_count, 2)
            self.assertEqual(qc.list_directory(), deleted)
            # Same total size but a replaced entry is also a real change, not proof of completeness.
            transport.list_directory.reset_mock()
            transport.list_directory.side_effect = [replaced, replaced]
            with patch("qc_extended.time.sleep"):
                self.assertEqual(qc.list_directory(refresh=True), replaced)
            self.assertEqual(transport.list_directory.call_count, 2)
            self.assertEqual(qc.list_directory(), replaced)
            # A malformed retry must not overwrite the last good cache.
            transport.list_directory.reset_mock()
            transport.list_directory.side_effect = [deleted, {"presets": "broken"}]
            with patch("qc_extended.time.sleep"), self.assertRaisesRegex(RuntimeError, "missing|incomplete"):
                qc.list_directory(refresh=True)
            self.assertEqual(qc.list_directory(), replaced)

    def test_set_lane_volume_scenes_proxy_keeps_transport_validation(self):
        transport = Mock()
        values = [0.557308, 0.468846, 0.595962, 0.4725, 0.543269, 0.493077, 0.541923, 0.580769]
        transport.set_lane_volume_scenes.return_value = values
        qc = ExtendedQuadCortex(transport)
        pointer = {"folder_key": "/media/p4/Presets/My Presets", "position": 65, "is_factory": False}
        self.assertEqual(qc.set_lane_volume_scenes(2, {"0": 0.557308, 1: 0.468846}, expected=pointer),
                         values)
        transport.set_lane_volume_scenes.assert_called_once_with(
            2, {0: 0.557308, 1: 0.468846}, expected=pointer)
        transport.set_lane_volume_scenes.reset_mock()
        transport.set_lane_volume_scenes.side_effect = QCError("specify normalized Volume values")
        with self.assertRaisesRegex(QCError, "normalized Volume"):
            qc.set_lane_volume_scenes(2, {"0": 2.0}, expected=pointer)
        self.assertIn("set_lane_volume_scenes", __import__("qc_control").ACTIONS)

    def test_tuner_writes_require_hidden_state_opt_in(self):
        qc = ExtendedQuadCortex(Mock())
        with self.assertRaisesRegex(ValueError, "hidden engaged state"):
            qc.configure_tuner(input_port_id=1)
        with self.assertRaisesRegex(ValueError, "available mono/pair"):
            qc.configure_tuner(input_port_id=7, allow_hidden_engaged_state=True)
        qc.transport.send.assert_not_called()

    def test_midi_numeric_validation_runs_before_opening_port(self):
        qc = ExtendedQuadCortex(Mock())
        with patch("qc_extended.midi.send") as send:
            for args in [(-1, 0, 1), (128, 0, 1), (1, True, 1), (1, 0, 17)]:
                with self.subTest(args=args), self.assertRaises(ValueError):
                    qc.midi_cc(*args)
            with self.assertRaises(ValueError): qc.midi_pc(128)
            with self.assertRaises(ValueError): qc.midi_pc(0, bank_lsb=13)
            with self.assertRaises(ValueError): qc.midi_pc(slot="9H", mini=True)
            send.assert_not_called()

    def test_io_numeric_values_and_types_are_preflighted(self):
        qc = ExtendedQuadCortex(Mock())
        for changes in [{"input_type": True}, {"input_zmode": float("nan")},
                        {"input_port_id": 1}, {"ground_lift": 2}, {"unknown": 0}]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                qc.io("in", 1, changes)
        with self.assertRaises(ValueError): qc.io("usb", "bad", {"dry_wet": .5})
        qc.transport.set_io_port.assert_not_called()

    def test_tempo_option_names_and_continuous_controls(self):
        qc = ExtendedQuadCortex(Mock())
        qc.set_tempo_param = Mock(return_value={"ok": True})
        self.assertEqual(qc.tempo_option("SUBDIVISIONS", 1), {"ok": True})
        index, raw = qc.set_tempo_param.call_args.args
        self.assertEqual(index, 7)
        self.assertAlmostEqual(raw, 1 / 3)
        with self.assertRaisesRegex(ValueError, "continuous"):
            qc.tempo_option("TEMPO", 1)
        with self.assertRaisesRegex(ValueError, "Only named"):
            qc.tempo_option(23, 1)

    def test_expression_and_stomp_label_readback_shape(self):
        preset = preset_for(prepare(recipe()))
        qc = ExtendedQuadCortex(Mock())
        qc.preset = Mock(return_value=preset)
        qc._wait = Mock(side_effect=lambda predicate, **kwargs: preset if predicate(preset) else
                        (_ for _ in ()).throw(AssertionError("readback predicate rejected mock state")))
        qc.transport.next_request_id.return_value = 1
        def echo(_name, message):
            if message.preset.single_stomp_labels:
                for key, value in message.preset.single_stomp_labels.items():
                    preset.single_stomp_labels[key] = value
            for chain in message.preset.chains:
                for update in chain.models:
                    model = preset.chains[chain.row].models[update.column]
                    model.bypass_expression.extend(update.bypass_expression)
                    model.expression_bypass_info.extend(update.expression_bypass_info)
        qc.transport.send.side_effect = echo
        qc.stomp_label(2, "Solo", single=True)
        qc.transport.send.assert_called_once()
        qc._wait.reset_mock()
        result = qc.expression_bypass(2, 0, pedal=2, mode=1, invert=True, delay_ms=250)
        self.assertTrue(result["readback"])

    def fake_qc(self):
        plan = prepare(recipe())
        p = preset_for(plan)
        qc = Mock()
        qc.preset.return_value = p
        qc.scene.return_value = 3
        qc.snapshot.return_value = {"path": "snapshot.json"}
        qc._wait.side_effect = lambda check: p if check(p) else (_ for _ in ()).throw(RuntimeError("readback"))
        qc.transport._read_save_folder.return_value = [{"is_readonly": False, "name": "", "key": ""}] * 256
        qc.transport.get_setlist_position.return_value = {
            "folder_key": "factory", "position": 38, "is_factory": True}
        qc.transport.save_verified.return_value = {"name": plan["name"], "position": 200}
        qc.transport.recall_verified.return_value = (p, {})
        return qc

    def test_build_rejects_unrequested_content_change(self):
        qc = self.fake_qc()
        saved = type(qc.preset.return_value)()
        saved.CopyFrom(qc.preset.return_value)
        saved.volume = .01
        qc.transport.recall_verified.return_value = (saved, {})
        with self.assertRaisesRegex(RuntimeError, "volume"):
            build(qc, recipe(), 200, "folder")

    def test_build_records_factory_to_user_metadata_changes(self):
        qc = self.fake_qc()
        source = qc.preset.return_value
        source.author_name = "Neural DSP"
        source.author_id = "factory-id"
        source.tags.extend(["Guitar", "Clean"])
        saved = type(source)()
        saved.CopyFrom(source)
        saved.author_name = "local-user"
        saved.author_id = "local-id"
        saved.ClearField("tags")
        qc.transport.recall_verified.return_value = (
            saved, {"folder_key": "user", "position": 200, "is_factory": False})
        with tempfile.TemporaryDirectory() as directory, \
             patch("qc_extended_build.DATA", Path(directory)):
            report = build(qc, recipe(), 200, "user")
        self.assertTrue(report["save_and_recall_verified"])
        self.assertEqual(report["allowed_metadata_changes"], {
            "author_name": {"source": "Neural DSP", "saved": "local-user"},
            "author_id": {"source": "factory-id", "saved": "local-id"},
            "tags": {"source": ["Guitar", "Clean"], "saved": []},
        })

    def test_build_rejects_metadata_change_without_factory_source(self):
        qc = self.fake_qc()
        source = qc.preset.return_value
        source.author_name = "Neural DSP"
        source.author_id = "factory-id"
        source.tags.extend(["Guitar"])
        saved = type(source)()
        saved.CopyFrom(source)
        saved.author_name = "local-user"
        saved.author_id = "local-id"
        saved.ClearField("tags")
        qc.transport.get_setlist_position.return_value = {
            "folder_key": "user", "position": 12, "is_factory": False}
        qc.transport.recall_verified.return_value = (
            saved, {"folder_key": "user", "position": 200, "is_factory": False})
        with self.assertRaisesRegex(RuntimeError, "author_id, author_name, tags"):
            build(qc, recipe(), 200, "user")

    def test_overwrite_requires_boolean(self):
        for value in ["false", 0, 1, None]:
            qc = self.fake_qc()
            with self.assertRaisesRegex(ValueError, "overwrite"):
                build(qc, recipe(), 200, "folder", value)
            qc.transport.clear_grid.assert_not_called()
            transport = Mock()
            with self.assertRaisesRegex(ValueError, "overwrite"):
                ExtendedQuadCortex(transport).save("test", 200, overwrite=value)
            transport.save_verified.assert_not_called()

    def test_restore_snapshot_returns_to_original_position_with_unsaved_edits(self):
        import json
        from qc_extended import plain
        source = preset_for(prepare(recipe()))
        stored = type(source)()
        stored.CopyFrom(source)
        stored.volume = .9
        position = {"folder_key": "user", "position": 38, "is_factory": False}
        transport = Mock(protocol_version="4.2")
        transport.get_setlist_position.side_effect = [
            {"folder_key": "factory", "position": 0, "is_factory": True},
            position]
        transport.get_current_preset.side_effect = [stored, stored, source]
        transport._read_save_folder.return_value = {38: {"name": source.name}}
        transport.recall_verified.return_value = (stored, position)
        qc = ExtendedQuadCortex(transport)
        qc.scene = Mock(return_value=3)
        snapshot = {"protocol": "4.2", "position": position, "scene": 3, "preset": plain(source)}
        with patch("pathlib.Path.read_text", return_value=json.dumps(snapshot)), \
             patch("qc_mcp.transfer._stage_preset") as stage:
            result = qc.restore("snapshot.json")
        stage.assert_called_once_with(transport, source)
        self.assertFalse(result["saved"])
        self.assertEqual(transport.recall_verified.call_args_list[0].args,
                         ("user", 38, False))

    def test_restore_working_same_factory_pointer_recalls_stored_exact_content(self):
        source = preset_for(prepare(recipe()))
        current = type(source)()
        current.CopyFrom(source)
        current.volume = .9
        pointer = {"folder_key": "factory", "position": 0, "is_factory": True}
        transport = Mock()
        transport.get_current_preset.side_effect = [current, source]
        transport.get_setlist_position.return_value = pointer
        transport.recall_verified.return_value = (source, pointer)
        with patch("qc_mcp.transfer._stage_preset") as stage:
            qc = ExtendedQuadCortex(transport)
            qc.scene = Mock(return_value=3)
            qc.restore_working(source, 3)
        transport._read_save_folder.assert_not_called()
        transport.recall_verified.assert_called_once_with("factory", 0, True)
        stage.assert_not_called()

    def test_restore_working_same_factory_pointer_stages_unsaved_source(self):
        source = preset_for(prepare(recipe()))
        source.volume = .7
        current = type(source)()
        current.CopyFrom(source)
        current.volume = .9
        stored = type(source)()
        stored.CopyFrom(source)
        stored.volume = .1
        staged = type(source)()
        staged.CopyFrom(source)
        staged.name = ""
        pointer = {"folder_key": "factory", "position": 0, "is_factory": True}
        transport = Mock()
        transport.get_current_preset.side_effect = [current, staged]
        transport.get_setlist_position.return_value = pointer
        transport.recall_verified.return_value = (stored, pointer)
        with patch("qc_mcp.transfer._stage_preset") as stage:
            qc = ExtendedQuadCortex(transport)
            qc.scene = Mock(return_value=3)
            qc.restore_working(source, 3)
        transport._read_save_folder.assert_not_called()
        transport.recall_verified.assert_called_once_with("factory", 0, True)
        stage.assert_called_once_with(transport, source)

    def test_restore_working_staged_factory_rejects_non_name_changes(self):
        source = preset_for(prepare(recipe()))
        source.volume = .7
        current = type(source)()
        current.CopyFrom(source)
        current.volume = .9
        stored = type(source)()
        stored.CopyFrom(source)
        stored.volume = .1
        staged = type(source)()
        staged.CopyFrom(source)
        staged.name = ""
        staged.volume = .2
        pointer = {"folder_key": "factory", "position": 0, "is_factory": True}
        transport = Mock()
        transport.get_current_preset.side_effect = [current, staged]
        transport.get_setlist_position.return_value = pointer
        transport.recall_verified.return_value = (stored, pointer)
        with patch("qc_mcp.transfer._stage_preset") as stage:
            qc = ExtendedQuadCortex(transport)
            qc.scene = Mock(return_value=3)
            with self.assertRaisesRegex(QCError, "volume"):
                qc.restore_working(source, 3)
        stage.assert_called_once_with(transport, source)

    def test_restore_fast_paths_detect_position_change_after_scene(self):
        for equal in [True, False]:
            source = preset_for(prepare(recipe()))
            current = type(source)()
            current.CopyFrom(source)
            if not equal:
                current.volume = .9
            home = {"folder_key": "user", "position": 38, "is_factory": False}
            transport = Mock()
            transport.get_setlist_position.side_effect = [home, dict(home, position=39)]
            transport.get_current_preset.side_effect = [current, source]
            transport._read_save_folder.return_value = {38: {"name": source.name}}
            transport.recall_verified.return_value = (source, home)
            qc = ExtendedQuadCortex(transport)
            qc.scene = Mock(return_value=3)
            with self.assertRaisesRegex(QCError, "position changed"):
                qc.restore_working(source, 3)

    def test_restore_external_positions(self):
        source = preset_for(prepare(recipe()))
        for target in [
            {"is_downloads": True, "downloads_key": "download"},
            {"is_plugin": True, "folder_key": "plugin", "plugin_key": "key"}]:
            transport = Mock()
            transport.get_setlist_position.side_effect = [None, target]
            transport.get_current_preset.return_value = source
            qc = ExtendedQuadCortex(transport)
            qc.scene = Mock(return_value=3)
            qc.restore_working(source, 3, position=target)
            self.assertEqual(transport.recall_verified.call_args.kwargs,
                             {"downloads_key": target.get("downloads_key", ""),
                              "plugin_key": target.get("plugin_key", "")})
            transport._read_save_folder.assert_not_called()

    def test_restore_snapshot_requires_position(self):
        import json
        transport = Mock(protocol_version="4.2")
        for snapshot in [{"protocol": "4.2"}, {"protocol": "4.2", "position": None}]:
            with patch("pathlib.Path.read_text", return_value=json.dumps(snapshot)):
                with self.assertRaisesRegex(ValueError, "no preset position"):
                    ExtendedQuadCortex(transport).restore("old.json")
        transport.recall_verified.assert_not_called()

    def test_restore_stored_recall_accepts_hash_and_rechecks_content(self):
        for corrupt_after_scene in [False, True]:
            source = preset_for(prepare(recipe()))
            source.hash = 123
            current = type(source)()
            current.CopyFrom(source)
            current.volume = .9
            recalled = type(source)()
            recalled.CopyFrom(source)
            recalled.hash = 456
            final = type(recalled)()
            final.CopyFrom(recalled)
            if corrupt_after_scene:
                final.volume = .01
            transport = Mock()
            transport.get_setlist_position.return_value = {
                "folder_key": "user", "position": 38, "is_factory": False}
            transport.get_current_preset.side_effect = [current, final]
            transport._read_save_folder.return_value = {38: {"name": source.name}}
            transport.recall_verified.return_value = (recalled, {})
            qc = ExtendedQuadCortex(transport)
            qc.scene = Mock(return_value=3)
            with patch("qc_mcp.transfer._stage_preset") as stage:
                if corrupt_after_scene:
                    with self.assertRaisesRegex(QCError, "volume"):
                        qc.restore_working(source, 3)
                else:
                    qc.restore_working(source, 3)
                stage.assert_not_called()

    def test_documented_cli_examples_bind(self):
        import inspect as signatures
        import json
        import re
        import qc_control
        reference = Path(__file__).resolve().parents[1] / "skills/quadcortex-control/references/api-reference.md"
        examples = re.findall(r"qc-control (\w+) --args '([^']+)'", reference.read_text(encoding="utf8"))
        self.assertGreaterEqual(len(examples), 3)
        for action, arguments in examples:
            self.assertIn(action, qc_control.ACTIONS)
            signatures.signature(getattr(ExtendedQuadCortex, action)).bind(None, **json.loads(arguments))

    def test_equal_split_endpoints_are_supported(self):
        value = recipe()
        value["splits"] = [{"row": 0, "start": 5, "end": 5}]
        self.assertEqual(prepare(value)["splits"][0], (5, 5))

    def test_build_verifies_after_recall(self):
        qc = self.fake_qc()
        with tempfile.TemporaryDirectory() as directory, patch("qc_extended_build.DATA", Path(directory)):
            report = build(qc, recipe(), 200, "folder")
        self.assertTrue(report["save_and_recall_verified"])
        qc.transport.recall_verified.assert_called_once_with("folder", 200)
        qc.set_default_scene.assert_called_once_with(0)
        qc.route.assert_any_call(2, input=1, output=19)
        qc.bypass.assert_called_once_with(2, 0, [False, True] * 4)
        self.assertEqual(qc.set.call_count, 8)

    def test_occupied_destination_never_clears_grid(self):
        qc = self.fake_qc()
        qc.transport._read_save_folder.return_value[200] = {"name": "existing", "key": "x", "is_readonly": False}
        with self.assertRaises(ValueError): build(qc, recipe(), 200, "folder")
        qc.transport.clear_grid.assert_not_called()

    def test_build_failure_restores_before_save(self):
        qc = self.fake_qc()
        qc.route.side_effect = RuntimeError("route failed")
        with self.assertRaisesRegex(RuntimeError, "Save attempted: False"):
            build(qc, recipe(), 200, "folder")
        qc.restore_working.assert_called_once_with(qc.preset.return_value, 3)
        qc.transport.save_verified.assert_not_called()

    def test_save_failure_never_retries_or_claims_restore(self):
        qc = self.fake_qc()
        qc.transport.save_verified.side_effect = RuntimeError("confirmation missing")
        with self.assertRaisesRegex(RuntimeError, "Save attempted: True"):
            build(qc, recipe(), 200, "folder")
        qc.transport.save_verified.assert_called_once()
        qc.restore_working.assert_not_called()


if __name__ == "__main__":
    unittest.main()
