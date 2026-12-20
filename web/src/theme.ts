import { createTheme } from '@mantine/core';

export const theme = createTheme({
  fontFamily:
    "'IBM Plex Sans Variable', 'Microsoft YaHei UI', 'PingFang SC', 'Noto Sans SC', sans-serif",
  fontFamilyMonospace: "'IBM Plex Mono', 'Microsoft YaHei UI', monospace",
  headings: {
    fontFamily:
      "'IBM Plex Sans Variable', 'Microsoft YaHei UI', 'PingFang SC', 'Noto Sans SC', sans-serif",
    fontWeight: '650',
  },
  primaryColor: 'acid',
  primaryShade: 5,
  defaultRadius: 'md',
  cursorType: 'pointer',
  colors: {
    acid: [
      '#f5ffd9',
      '#ebffb5',
      '#e0ff8e',
      '#d7fc73',
      '#cff56a',
      '#c6f15a',
      '#b3e148',
      '#93bf35',
      '#749a27',
      '#58761a',
    ],
    ember: [
      '#fff1e6',
      '#ffe0c7',
      '#ffc9a0',
      '#ffad72',
      '#ff8e4a',
      '#ff7733',
      '#f25f1c',
      '#cc4b12',
      '#a23b11',
      '#7e2f11',
    ],
  },
  black: '#07090b',
  white: '#f3f0e7',
});
