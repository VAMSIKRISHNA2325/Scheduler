"use client";

import type { Config, Data, Layout } from "plotly.js";
import { useEffect, useRef, useState } from "react";

import type { components } from "@/lib/api/generated/schema";

type Comparison = components["schemas"]["PlannedSimulationComparison"];

const labels: Record<string, string> = {
  estimatedCostPaise: "Estimated cost (paise)",
  exactOvertimeMinutes: "Exact overtime (minutes)",
  makespanMinutes: "Makespan (minutes)",
  onTimeRateBp: "On-time rate (basis points)",
  totalTardinessMinutes: "Tardiness (minutes)",
};

export function PlannedSimulationChart({
  comparisons,
}: {
  comparisons: Record<string, Comparison>;
}) {
  const keys = Object.keys(comparisons).sort();
  const [metric, setMetric] = useState(keys[0] ?? "");
  const chartRef = useRef<HTMLDivElement>(null);
  const selected = comparisons[metric];
  useEffect(() => {
    const node = chartRef.current;
    if (!node || !selected) return;
    let active = true;
    void import("plotly.js-dist-min").then((module) => {
      if (!active) return;
      const errorPlus =
        selected.confidenceInterval95High === null ||
        selected.confidenceInterval95High === undefined
          ? 0
          : selected.confidenceInterval95High - selected.simulatedMean;
      const errorMinus =
        selected.confidenceInterval95Low === null || selected.confidenceInterval95Low === undefined
          ? 0
          : selected.simulatedMean - selected.confidenceInterval95Low;
      const data: Data[] = [
        {
          error_y: {
            array: [0, errorPlus],
            arrayminus: [0, errorMinus],
            color: "#87341f",
            symmetric: false,
            type: "data",
            visible: errorPlus > 0 || errorMinus > 0,
          },
          marker: { color: ["#1f6e5a", "#ba4a2a"] },
          text: [selected.plannedValue.toFixed(2), selected.simulatedMean.toFixed(2)],
          textposition: "outside",
          type: "bar",
          x: ["Planned", "Simulated mean"],
          y: [selected.plannedValue, selected.simulatedMean],
        },
      ];
      const layout: Partial<Layout> = {
        autosize: true,
        font: { color: "#13231f", family: "IBM Plex Sans, sans-serif" },
        height: 390,
        margin: { b: 60, l: 80, r: 30, t: 35 },
        paper_bgcolor: "#fffcf4",
        plot_bgcolor: "#f7f4ec",
        showlegend: false,
        yaxis: {
          gridcolor: "#d8d9d1",
          rangemode: "tozero",
          title: { text: labels[metric] ?? metric },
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
  }, [metric, selected]);
  if (!selected) return null;
  return (
    <div>
      <label className="form-field chart-metric-select">
        Chart metric
        <select
          aria-label="Simulation chart metric"
          value={metric}
          onChange={(event) => setMetric(event.target.value)}
        >
          {keys.map((key) => (
            <option key={key} value={key}>
              {labels[key] ?? key}
            </option>
          ))}
        </select>
      </label>
      <div
        aria-label="Planned versus simulated mean chart"
        className="comparison-chart"
        ref={chartRef}
        role="img"
      />
      <p className="chart-alternative">
        Error whiskers show the 95% confidence interval for the simulated mean when at least two
        replications are available. Exact values are in the table.
      </p>
    </div>
  );
}
