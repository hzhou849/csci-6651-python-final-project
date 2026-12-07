export function resolveBreakpoint(widthPx, config = DEFAULT_CONFIG) {
  const tiers = [
    { key: 'xs',  minWidth: 0 },
    { key: 'sm',  minWidth: 576 },
    { key: 'md',  minWidth: 768 },
    { key: 'lg',  minWidth: 992 },
    { key: 'xl',  minWidth: 1200 },
    { key: '2xl', minWidth: 1400 },
  ];
  let active = tiers[0];
  for (const t of tiers) {
    if (widthPx >= t.minWidth) active = t;
  }
  return { key: active.key, ...(config.breakpoints[active.key] || config.breakpoints.md) };
}


export const CHART_BREAKPOINTS = {
    "xs": {
      "height": 240,
      "marginScale": 0.85,
      "tickDensity": "compact",
      "fontSize": 10
    },
    "sm": {
      "height": 270,
      "marginScale": 0.92,
      "tickDensity": "compact",
      "fontSize": 10
    },
    "md": {
      "height": 320,
      "marginScale": 1,
      "tickDensity": "normal",
      "fontSize": 10
    },
    "lg": {
      "height": 360,
      "marginScale": 1,
      "tickDensity": "normal",
      "fontSize": 10
    },
    "xl": {
      "height": 400,
      "marginScale": 1.1,
      "tickDensity": "spacious",
      "fontSize": 11
    },
    "2xl": {
      "height": 440,
      "marginScale": 1.15,
      "tickDensity": "spacious",
      "fontSize": 12
    }
  };