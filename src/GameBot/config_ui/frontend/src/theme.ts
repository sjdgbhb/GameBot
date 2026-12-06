import type { GlobalThemeOverrides } from 'naive-ui'

// 贴合 mockup.html 设计稿配色的主题覆盖
export const themeOverrides: GlobalThemeOverrides = {
  common: {
    primaryColor: '#c98a2e',
    primaryColorHover: '#e8a33d',
    primaryColorPressed: '#a06a20',
    primaryColorSuppl: '#c98a2e',
    successColor: '#4cc38a',
    successColorHover: '#5fd39a',
    successColorPressed: '#3fb379',
    bodyColor: '#151514',
    cardColor: '#1e1e1c',
    modalColor: '#1e1e1c',
    popoverColor: '#242422',
    tableColor: '#1e1e1c',
    inputColor: 'rgba(27,29,35,1)',
    actionColor: 'rgba(255,255,255,0.04)',
    borderColor: 'rgba(255,255,255,0.09)',
    dividerColor: 'rgba(255,255,255,0.07)',
    borderRadius: '7px',
    borderRadiusSmall: '5px',
    fontSize: '13px',
    fontSizeMini: '11px',
    fontSizeTiny: '11px',
    fontSizeSmall: '12.5px',
    fontSizeMedium: '13px',
    fontFamily: '"Microsoft YaHei","PingFang SC",system-ui,sans-serif',
    textColorBase: '#eae6dc',
    textColor1: '#eae6dc',
    textColor2: '#b0a99c',
    textColor3: '#7a7468',
    hoverColor: 'rgba(255,255,255,0.06)'
  },
  Card: {
    color: '#1e1e1c',
    borderColor: 'rgba(255,255,255,0.05)',
    borderRadius: '10px',
    paddingMedium: '8px 18px 14px',
    titleFontSizeMedium: '14px'
  },
  Input: {
    color: '#151514',
    colorFocus: '#151514',
    border: '1px solid rgba(255,255,255,0.09)',
    borderHover: '1px solid rgba(255,255,255,0.18)',
    borderFocus: '1px solid rgba(232,163,61,0.55)',
    boxShadowFocus: '0 0 0 2px rgba(232,163,61,0.15)',
    heightMedium: '32px',
    fontSizeMedium: '13px',
    borderRadius: '7px'
  },
  Select: {
    peers: {
      InternalSelection: {
        color: '#151514',
        colorActive: '#151514',
        border: '1px solid rgba(255,255,255,0.09)',
        borderHover: '1px solid rgba(255,255,255,0.18)',
        borderFocus: '1px solid rgba(232,163,61,0.55)',
        borderActive: '1px solid rgba(232,163,61,0.55)',
        boxShadowFocus: '0 0 0 2px rgba(232,163,61,0.15)',
        boxShadowActive: '0 0 0 2px rgba(232,163,61,0.15)',
        heightMedium: '32px',
        fontSizeMedium: '13px',
        borderRadius: '7px'
      },
      InternalSelectMenu: {
        color: '#242422',
        optionColorActive: 'rgba(232,163,61,0.15)',
        optionColorPending: 'rgba(255,255,255,0.06)'
      }
    }
  },
  Button: {
    heightMedium: '33px',
    fontSizeMedium: '13px',
    fontWeight: '500',
    borderRadiusMedium: '7px',
    color: 'rgba(255,255,255,0.05)',
    colorHover: 'rgba(255,255,255,0.09)',
    colorPressed: 'rgba(255,255,255,0.07)',
    colorFocus: 'rgba(255,255,255,0.07)',
    border: '1px solid rgba(255,255,255,0.10)',
    borderHover: '1px solid rgba(255,255,255,0.18)',
    borderPressed: '1px solid rgba(255,255,255,0.14)',
    borderFocus: '1px solid rgba(255,255,255,0.14)',
    textColor: '#cfc9bc',
    textColorHover: '#eae6dc',
    textColorPressed: '#eae6dc',
    textColorFocus: '#eae6dc'
  },
  Switch: {
    railColorActive: '#e8a33d'
  },
  Tag: {
    borderRadius: '4px'
  },
  DataTable: {
    thColor: '#1e1e1c',
    tdColor: '#1e1e1c',
    thColorHover: '#1e1e1c',
    tdColorHover: 'rgba(255,255,255,0.03)',
    borderColor: 'rgba(255,255,255,0.07)',
    thTextColor: '#7a7468',
    tdTextColor: '#b0a99c',
    fontSizeMedium: '12.5px'
  },
  Table: {
    thColor: '#1e1e1c',
    tdColor: '#1e1e1c',
    borderColor: 'rgba(255,255,255,0.07)',
    thTextColor: '#7a7468',
    tdTextColor: '#b0a99c',
    fontSizeMedium: '12.5px'
  }
}
