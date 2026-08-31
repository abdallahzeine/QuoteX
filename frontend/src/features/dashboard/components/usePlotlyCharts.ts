import { useEffect, type RefObject } from 'react'
import type { DashboardData } from '../../../api/dashboard'

const COLORS = {
  primary: '#852221',
  success: '#5aa59b',
  accent: '#e3b97c',
  secondary: '#434343',
  background: '#f4f1ee',
  text: '#1a1a1a',
  textMuted: '#666666',
}

const PLOTLY_CDN = 'https://cdn.plot.ly/plotly-2.35.2.min.js'

type PlotlyStatic = {
  newPlot: (
    el: HTMLElement,
    data: object[],
    layout?: object,
    config?: object,
  ) => Promise<unknown>
  purge: (el: HTMLElement) => void
}

function getPlotly(): PlotlyStatic | undefined {
  return (window as unknown as { Plotly?: PlotlyStatic }).Plotly
}

let plotlyLoading: Promise<PlotlyStatic> | null = null

function loadPlotly(): Promise<PlotlyStatic> {
  const existing = getPlotly()
  if (existing) return Promise.resolve(existing)
  if (plotlyLoading) return plotlyLoading
  plotlyLoading = new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = PLOTLY_CDN
    script.async = true
    script.onload = () => {
      const p = getPlotly()
      if (p) resolve(p)
      else reject(new Error('Plotly failed to load'))
    }
    script.onerror = () => reject(new Error('Plotly failed to load'))
    document.head.appendChild(script)
  })
  return plotlyLoading
}

export function usePlotlyCharts(
  revenueEl: RefObject<HTMLDivElement | null>,
  salesEl: RefObject<HTMLDivElement | null>,
  data: DashboardData | null,
) {
  useEffect(() => {
    if (!data) return
    let cancelled = false
    const rev = revenueEl.current
    const sales = salesEl.current

    void loadPlotly().then((Plotly) => {
      if (cancelled || !rev || !sales) return

      void Plotly.newPlot(
        rev,
        [
          {
            x: data.revenue_chart.labels,
            y: data.revenue_chart.values,
            type: 'scatter',
            mode: 'lines+markers',
            fill: 'tozeroy',
            fillcolor: 'rgba(133, 34, 33, 0.1)',
            line: { color: COLORS.primary, width: 3, shape: 'spline' },
            marker: {
              color: COLORS.primary,
              size: 8,
              line: { color: '#ffffff', width: 2 },
            },
            hovertemplate: '<b>%{x}</b><br>Revenue: $%{y:,.0f}<extra></extra>',
          },
        ],
        {
          paper_bgcolor: 'transparent',
          plot_bgcolor: 'transparent',
          margin: { t: 20, r: 20, b: 40, l: 80 },
          showlegend: false,
          xaxis: {
            gridcolor: 'rgba(0,0,0,0)',
            tickcolor: COLORS.textMuted,
            tickfont: { color: COLORS.textMuted },
          },
          yaxis: {
            gridcolor: COLORS.background,
            gridwidth: 1,
            tickcolor: COLORS.textMuted,
            tickfont: { color: COLORS.textMuted },
            tickformat: '$,.0f',
          },
          font: { family: 'Inter, sans-serif' },
        },
        { responsive: true, displayModeBar: false },
      )

      void Plotly.newPlot(
        sales,
        [
          {
            labels: data.sales_chart.labels,
            values: data.sales_chart.values,
            type: 'pie',
            hole: 0.45,
            marker: {
              colors: [COLORS.primary, COLORS.success, COLORS.accent, COLORS.secondary],
              line: { color: '#ffffff', width: 2 },
            },
            textinfo: 'percent',
            textposition: 'inside',
            textfont: { color: '#ffffff', size: 12, family: 'Inter, sans-serif' },
            hovertemplate: '<b>%{label}</b><br>%{percent}<br>$%{value:,.0f}<extra></extra>',
          },
        ],
        {
          paper_bgcolor: 'transparent',
          plot_bgcolor: 'transparent',
          margin: { t: 20, r: 20, b: 20, l: 20 },
          showlegend: true,
          legend: {
            orientation: 'h',
            x: 0.5,
            xanchor: 'center',
            y: -0.2,
            font: { color: COLORS.text, size: 12, family: 'Inter, sans-serif' },
          },
          font: { family: 'Inter, sans-serif' },
        },
        { responsive: true, displayModeBar: false },
      )
    })

    return () => {
      cancelled = true
      const Plotly = getPlotly()
      if (Plotly) {
        if (rev) Plotly.purge(rev)
        if (sales) Plotly.purge(sales)
      }
    }
  }, [data, revenueEl, salesEl])
}
