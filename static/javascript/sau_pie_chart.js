import * as d3 from 'd3';
import { resolveBreakpoint } from './sau_base.js';

export const DEFAULT_CONFIG = {
  "themeId": "default-d3",
  "chartType": "pie",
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
  "labels": {
    "title": "",
    "subtitle": "",
    "kpiLabel": "Total Volume"
  },
  "axes": {
    "xLabel": "Month",
    "yLabel": "Value",
    "yPrefix": "",
    "ySuffix": "k",
    "yMin": "",
    "yMax": "",
    "xRotation": 0,
    "showXAxis": true,
    "showYAxis": true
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
 * Initialize a responsive D3 v7 chart inside a DOM selector (e.g. '#my_chart').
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
    const ax = config.axes || {};
    const showX = ax.showXAxis !== false;
    const showY = ax.showYAxis !== false;
    const xRot = Number(ax.xRotation || 0);
    const hasXLabel = showX && Boolean(ax.xLabel);
    const hasYLabel = showY && Boolean(ax.yLabel);

    const m = {
      top: 20,
      right: 24,
      bottom: (showX ? 32 : 12) + (hasXLabel ? 18 : 0) + (xRot !== 0 ? 18 : 0),
      left: (showY ? 44 : 16) + (hasYLabel ? 18 : 0),
    };
    const innerW = width - m.left - m.right;
    const innerH = height - m.top - m.bottom;
    rootG.attr('transform', `translate(${m.left},${m.top})`);

    const labels = newData[0]?.values.map(d => d.label) || [];
    const x = d3.scalePoint().domain(labels).range([0, innerW]).padding(0.15);
    const dataMax = d3.max(newData, s => d3.max(s.values, d => d.value)) || 100;
    const yMin = ax.yMin !== '' && ax.yMin != null ? Number(ax.yMin) : 0;
    const yMax = ax.yMax !== '' && ax.yMax != null ? Number(ax.yMax) : dataMax * 1.1;
    const y = d3.scaleLinear().domain([yMin, yMax]).nice().range([innerH, 0]);
    const fmtY = d => `${ax.yPrefix || ''}${d}${ax.ySuffix || ''}`;

    // X-Axis & Label
    const xAxisG = rootG.selectAll('.x-axis').data(showX ? [null] : []).join('g')
      .attr('class', 'x-axis')
      .attr('transform', `translate(0,${innerH})`)
      .call(d3.axisBottom(x).tickSizeOuter(0));
    if (xRot !== 0) {
      xAxisG.selectAll('text').attr('text-anchor', 'end').attr('dx', '-0.5em').attr('dy', '0.25em').attr('transform', `rotate(${xRot})`);
    }
    rootG.selectAll('.d3-x-label').data(hasXLabel ? [ax.xLabel] : []).join('text')
      .attr('class', 'd3-x-label')
      .attr('x', innerW / 2).attr('y', innerH + m.bottom - 4)
      .attr('text-anchor', 'middle').attr('fill', config.surface.textMuted)
      .text(d => d);

    // Y-Axis & Label
    rootG.selectAll('.y-axis').data(showY ? [null] : []).join('g')
      .attr('class', 'y-axis')
      .call(d3.axisLeft(y).ticks(5).tickFormat(fmtY).tickSizeOuter(0));
    rootG.selectAll('.d3-y-label').data(hasYLabel ? [ax.yLabel] : []).join('text')
      .attr('class', 'd3-y-label')
      .attr('transform', 'rotate(-90)')
      .attr('x', -innerH / 2).attr('y', -m.left + 14)
      .attr('text-anchor', 'middle').attr('fill', config.surface.textMuted)
      .text(d => d);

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
    // Pie sits on the left; the key is drawn in the space to its right
    const legendWidth = Math.min(180, Math.floor(width * 0.4));
    const pieWidth = width - legendWidth;
    const radius = Math.min(pieWidth, height) / 2 - 16;
    const innerR = config.chartType === 'donut' ? radius * (config.geometry.innerRadiusPct / 100) : 0;
    const cx = pieWidth / 2;
    const cy = height / 2;

    const pieG = rootG.selectAll('g.d3-pie').data([null]).join('g')
      .attr('class', 'd3-pie')
      .attr('transform', `translate(${cx},${cy})`);

    const pie = d3.pie().value(d => d.value).sort(null).padAngle(config.geometry.padAngle);
    const arc = d3.arc().innerRadius(innerR).outerRadius(radius).cornerRadius(config.geometry.cornerRadius);
    const colorFor = (_, i) => config.palette[i % config.palette.length];

    pieG.selectAll('path.d3-slice')
      .data(pie(newData), d => d.data.id)
      .join('path')
      .attr('class', 'd3-slice')
      .attr('fill', colorFor)
      .attr('stroke', config.surface.cardSurface)
      .attr('stroke-width', config.geometry.sliceBorderWidth)
      .transition().duration(duration)
      .attr('d', arc);

    // Key: one row per slice with a color swatch, the sector name and its percent
    const rowHeight = 20;
    const keyTop = Math.max(8, (height - newData.length * rowHeight) / 2);
    const keyLeft = pieWidth + 8;
    const fontSize = bp.fontSize || 11;

    const key = rootG.selectAll('g.d3-legend').data([null]).join('g')
      .attr('class', 'd3-legend')
      .attr('transform', `translate(${keyLeft},${keyTop})`);

    const rows = key.selectAll('g.d3-legend-row')
      .data(newData, d => d.id)
      .join(enter => {
        const g = enter.append('g').attr('class', 'd3-legend-row');
        g.append('rect').attr('width', 12).attr('height', 12).attr('rx', 2);
        g.append('text').attr('x', 18).attr('y', 10).attr('class', 'd3-legend-text');
        return g;
      })
      .attr('transform', (_, i) => `translate(0,${i * rowHeight})`);

    rows.select('rect').attr('fill', (_, i) => config.palette[i % config.palette.length]);
    rows.select('text')
      .style('font-size', `${fontSize}px`)
      .style('fill', config.surface.textPrimary)
      .text(d => `${d.id} (${Number(d.value).toFixed(1)}%)`);
  }
}

/**
 * Clean up ResizeObserver and remove SVG DOM nodes.
 */
/**
 * Build a single zero-valued slice. Used to draw an empty pie before the real data arrives.
 */
export function buildPlaceholderSlices() {
  return [{ id: 'placeholder', value: 0 }];
}

export function destroyChart(chartInstance) {
  if (chartInstance?.observer) chartInstance.observer.disconnect();
  if (chartInstance?.svg) chartInstance.svg.remove();
}

/* --- Example Usage with <div id="my_chart"></div> --- */
// import config from './d3-chart-config.json' assert { type: 'json' };
// const initialData = [
//   { id: 'slice-0', name: 'Segment A', value: 42 },
//   { id: 'slice-1', name: 'Segment B', value: 28 },
//   { id: 'slice-2', name: 'Segment C', value: 19 },
//   { id: 'slice-3', name: 'Segment D', value: 11 },
// ];
// const chart = initChart('#my_chart', initialData, config);
// updateChart(chart, updatedData);
