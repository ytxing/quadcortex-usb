"""Static checks for the local web UI signal-chain presentation."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIGNAL_CHAIN = ROOT / "web" / "src" / "components" / "SignalChain.tsx"
STYLES = ROOT / "web" / "src" / "styles.css"
WIRES = ROOT / "web" / "src" / "signalWires.ts"


def css_block(styles: str, selector: str) -> str:
    return styles.split(f"{selector} {{", 1)[1].split("}", 1)[0]


class SignalChainPresentationTests(unittest.TestCase):
    def test_split_and_branch_explanatory_text_is_removed(self):
        source = SIGNAL_CHAIN.read_text(encoding="utf-8")
        for phrase in ("Split 列", "Mix 列", "是 Row", "此行为", "此行未显示完整端口路由", "split-note",
                       "Split 分支 · Row"):
            self.assertNotIn(phrase, source)
        self.assertNotIn(".split-note", STYLES.read_text(encoding="utf-8"))

    def test_branch_rows_show_branch_endpoints_instead_of_fake_ports(self):
        source = SIGNAL_CHAIN.read_text(encoding="utf-8")
        self.assertNotIn("分支起点", source)
        self.assertNotIn("分支汇合", source)
        self.assertNotIn("BRANCH IN", source)
        self.assertNotIn("BRANCH OUT", source)
        self.assertIn("branch-port-spacer", source)

    def test_svg_wires_are_measured_from_the_grid(self):
        source = SIGNAL_CHAIN.read_text(encoding="utf-8")
        self.assertIn("<svg", source)
        self.assertIn('className="signal-wires"', source)
        self.assertIn("ResizeObserver", source)
        self.assertIn("buildSignalWires", source)
        self.assertIn("measureWireRows", source)
        self.assertIn("preset.routing", source)

    def test_cell_measurement_excludes_rail_and_uses_real_cell_selector(self):
        source = WIRES.read_text(encoding="utf-8")
        self.assertIn(":scope > .block-card, :scope > .slot-empty", source)
        self.assertNotIn("slots.children", source)
        self.assertNotIn("Array.from(slots.children)", source)
        chain = SIGNAL_CHAIN.read_text(encoding="utf-8")
        self.assertNotIn("slots.children", chain)

    def test_wire_overlay_sits_above_empty_slots_and_below_module_cards(self):
        styles = STYLES.read_text(encoding="utf-8")
        wire = css_block(styles, ".signal-wires")
        card = css_block(styles, ".block-card")
        empty = css_block(styles, ".slot-empty")
        port = css_block(styles, ".port")
        self.assertIn("pointer-events: none", wire)
        self.assertIn("position: absolute", wire)
        wire_z = int(wire.split("z-index:", 1)[1].split(";", 1)[0].strip())
        card_z = int(card.split("z-index:", 1)[1].split(";", 1)[0].strip())
        empty_z = int(empty.split("z-index:", 1)[1].split(";", 1)[0].strip())
        port_z = int(port.split("z-index:", 1)[1].split(";", 1)[0].strip())
        self.assertGreater(card_z, wire_z)
        self.assertGreater(wire_z, empty_z)
        self.assertGreater(wire_z, port_z)

    def test_wire_geometry_module_covers_branch_and_next_row_feed(self):
        source = WIRES.read_text(encoding="utf-8")
        self.assertIn("for (const upperIndex of [0, 2])", source)
        self.assertIn("split_start", source)
        self.assertIn("split_end", source)
        self.assertIn("incoming_from", source)
        self.assertIn("inputJack", source)
        self.assertIn("outputJack", source)
        styles = STYLES.read_text(encoding="utf-8")
        self.assertIn(".wire-path.is-branch", styles)
        self.assertIn(".wire-path.is-feed", styles)


if __name__ == "__main__":
    unittest.main()
