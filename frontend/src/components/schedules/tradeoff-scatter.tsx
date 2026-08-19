"use client";

import type { Config, Data, Layout } from "plotly.js";
import { useEffect, useRef } from "react";

import type { ScheduleRun } from "./schedule-model";

export function TradeoffScatter({ runs }: { runs: ScheduleRun[] }) {
  const chartRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const node = chartRef.current;
    if (!node) return;
    let active = true;
    void import("plotly.js-dist-min").then((module) => {
      if (!active) return;
      const data: Data[] = [
        {
          hovertemplate: "<b>%{text}</b><br>Cost ₹%{x:,.2f}<br>On time %{y:.1f}%<extra></extra>",
          marker: {
            color: runs.map((run) => run.metrics?.totalExactOvertimeMinutes ?? 0),
            colorbar: { title: { text: "Overtime min" } },
            colorscale: [
              [0, "#1f6e5a"],
              [1, "#ba4a2a"],
            ],
            line: { color: "#13231f", width: 1 },
            size: 16,
          },
          mode: "text+markers",
          text: runs.map((run) => run.name),
          textposition: "top center",
          type: "scatter",
          x: runs.map((run) => (run.metrics?.totalEstimatedCostPaise ?? 0) / 100),
          y: runs.map((run) => (run.metrics?.onTimeRateBp ?? 0) / 100),
        },
      ];
      const layout: Partial<Layout> = {
        autosize: true,
        font: { color: "#13231f", family: "IBM Plex Sans, sans-serif" },
        height: 430,
        margin: { b: 70, l: 80, r: 35, t: 35 },
        paper_bgcolor: "#fffcf4",
        plot_bgcolor: "#f7f4ec",
        xaxis: { gridcolor: "#d8d9d1", title: { text: "Estimated cost (INR)" }, zeroline: false },
        yaxis: {
          gridcolor: "#d8d9d1",
          range: [0, 105],
          title: { text: "On-time rate (%)" },
          zeroline: false,
        },
      };
      const config: Partial<Config> = { displaylogo: false, responsive: true };
      void module.default.newPlot(node, data, layout, config);
    });
    return () => {
      active = false;
      void import("plotly.js-dist-min").then((module) => module.default.purge(node));
    };
  }, [runs]);
  return (
    <div
      aria-label="Cost, on-time rate, and overtime trade-off scatter chart"
      className="comparison-chart"
      ref={chartRef}
      role="img"
    />
  );
}
