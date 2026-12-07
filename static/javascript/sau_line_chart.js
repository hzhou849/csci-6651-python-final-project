import * as d3 from 'd3';
import { resolveBreakpoint } from './sau_base.js';

export const DEFAULT_CONFIG = {
  "themeId": "default-d3",
  "chartType": "line",
  "responsiveMode": "media",
  "palette": [
    "#4682b4",
    "#ff7f0e",
    "#2ca02c",
    "#d62728",
    "#9467bd",
    "#8c564b"
  ],
  "surface": {
    "stageBg": "#ffffff",
    "cardSurface": "#ffffff",
    "cardBorder": "#e5e7eb",
    "gridColor": "#e5e5e5",
    "textPrimary": "#111111",
    "textMuted": "#333333",
    "tooltipBg": "#ffffff",
    "tooltipText": "#111111",
    "flatCard": true
  },
  "typography": {
    "fontFamily": "system-ui, -apple-system, sans-serif"
  },
  "geometry": {
    "authenticAxes": true,
    "curveType": "curveLinear",
    "strokeWidth": 1.5,
    "pointRadius": 3.5,
    "showPoints": false,
    "areaOpacity": 0.35,
    "gradientFill": false,
    "showGrid": true,
    "dashedGrid": false,
    "innerRadiusPct": 62,
    "cornerRadius": 0,
    "padAngle": 0.005,
    "sliceBorderWidth": 1,
    "showSliceLabels": true,
    "showCenterKpi": true,
    "cardRadius": 0,
    "cardPadding": 16,
    "fontFamily": "system-ui, -apple-system, sans-serif",
    "legendPosition": "top",
    "transitionMs": 550
  },
  "breakpoints": {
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
  }
};


/**
 * Initialize a responsive D3 chart inside a DOM selector
 * @param {string|HTMLElement} selector - CSS selector or DOM element
 * @param {Array} initialData - Dataset matching the selected chartType
 * @param {Object} config - Imported d3-chart-config.json object
 */
export function initChart(selector, initialData, config = DEFAULT_CONFIG) {
  const container = typeof selector === 'string' ? document.querySelector(selector) : selector;
  if (!container) throw new Error(`Chart container not found: ${selector}`);

  container.classList.add('d3-chart-card');
  const svg = d3.select(container)
    .append('svg')
    .attr('class', 'd3-chart-svg')
    .style('font-family', config.typography.fontFamily);

  const rootG = svg.append('g').attr('class', 'd3-chart-root');

  const instance = { container, svg, rootG, config, data: initialData, observer: null };

  // Re-render smoothly whenever the Bootstrap 6.0 container resizes
  instance.observer = new ResizeObserver(() => {
    updateChart(instance, instance.data, { animate: false });
  });
  instance.observer.observe(container);

  updateChart(instance, initialData, { animate: true });
  return instance;
}

/**
 * Update an existing chart instance with new data using D3 .join() & .transition().
 * @param {Object} chartInstance - Returned from initChart()
 * @param {Array} newData - Updated dataset
 * @param {Object} options - { animate: boolean }
 */
export function updateChart(chartInstance, newData, options = { animate: true }) {
  chartInstance.data = newData;
  const { container, svg, rootG, config } = chartInstance;
  const width = Math.max(240, Math.floor(container.clientWidth || 600));
  const bp = resolveBreakpoint(width, config);
  const height = bp.height;
  const duration = options.animate ? config.geometry.transitionMs : 0;

  svg.attr('viewBox', `0 0 ${width} ${height}`).attr('height', height);

  if (config.chartType === 'line' || config.chartType === 'area') {
    const m = { top: 20, right: 30, bottom: 30, left: 40 };
    const innerW = width - m.left - m.right;
    const innerH = height - m.top - m.bottom;
    rootG.attr('transform', `translate(${m.left},${m.top})`);

    const labels = newData[0]?.values.map(d => d.label) || [];
    const x = d3.scalePoint().domain(labels).range([0, innerW]).padding(0.15);
    const maxY = d3.max(newData, s => d3.max(s.values, d => d.value)) || 100;
    const y = d3.scaleLinear().domain([0, maxY * 1.1]).nice().range([innerH, 0]);

    // Axes
    rootG.selectAll('.x-axis').data([null]).join('g')
      .attr('class', 'x-axis')
      .attr('transform', `translate(0,${innerH})`)
      .call(d3.axisBottom(x).tickSizeOuter(0));

    rootG.selectAll('.y-axis').data([null]).join('g')
      .attr('class', 'y-axis')
      .call(d3.axisLeft(y).ticks(5).tickSizeOuter(0));

    const curve = d3[config.geometry.curveType] || d3.curveLinear;
    const lineGen = d3.line().x(d => x(d.label)).y(d => y(d.value)).curve(curve);

    // Line paths with .join() and .transition()
    rootG.selectAll('path.d3-series-line')
      .data(newData, d => d.id)
      .join('path')
      .attr('class', 'd3-series-line')
      .attr('fill', 'none')
      .attr('stroke', (_, i) => config.palette[i % config.palette.length])
      .attr('stroke-width', config.geometry.strokeWidth)
      .transition().duration(duration)
      .attr('d', d => lineGen(d.values));
  } else {
    const radius = Math.min(width, height) / 2 - 16;
    const innerR = config.chartType === 'donut' ? radius * (config.geometry.innerRadiusPct / 100) : 0;
    rootG.attr('transform', `translate(${width / 2},${height / 2})`);

    const pie = d3.pie().value(d => d.value).sort(null).padAngle(config.geometry.padAngle);
    const arc = d3.arc().innerRadius(innerR).outerRadius(radius).cornerRadius(config.geometry.cornerRadius);

    rootG.selectAll('path.d3-slice')
      .data(pie(newData), d => d.data.id)
      .join('path')
      .attr('class', 'd3-slice')
      .attr('fill', (_, i) => config.palette[i % config.palette.length])
      .attr('stroke', config.surface.cardSurface)
      .attr('stroke-width', config.geometry.sliceBorderWidth)
      .transition().duration(duration)
      .attr('d', arc);
  }
}

/**
 * Clean up ResizeObserver and remove SVG DOM nodes.
 */
/**
 * Build a zero-valued line series over the last `days` calendar days.
 * Used to draw an empty chart before the real data arrives.
 * @param {number} days - Number of days, ending today
 */
export function buildPlaceholderSeries(days = 7) {
  const values = [];
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date();
    d.setDate(d.getDate() - i);
    values.push({ label: d.toLocaleDateString('en-CA'), value: 0 }); // en-CA gives YYYY-MM-DD
  }
  return [{ id: 'placeholder', values }];
}

export function destroyChart(chartInstance) {
  if (chartInstance?.observer) chartInstance.observer.disconnect();
  if (chartInstance?.svg) chartInstance.svg.remove();
}
