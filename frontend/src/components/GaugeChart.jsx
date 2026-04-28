import React from 'react';
import { RadialBarChart, RadialBar, PolarAngleAxis } from 'recharts';

function getColor(score) {
  if (score >= 0.8) return '#22c55e';
  if (score >= 0.6) return '#eab308';
  return '#ef4444';
}

export default function GaugeChart({ score }) {
  const percentage = Math.round(score * 100);
  const color = getColor(score);

  const data = [{ value: percentage, fill: color }];

  return (
    <div className="flex flex-col items-center">
      <div className="relative">
        <RadialBarChart
          width={200}
          height={120}
          cx={100}
          cy={110}
          innerRadius={70}
          outerRadius={100}
          startAngle={180}
          endAngle={0}
          data={data}
        >
          <PolarAngleAxis type="number" domain={[0, 100]} tick={false} />
          <RadialBar dataKey="value" cornerRadius={4} background={{ fill: '#e5e7eb' }} />
        </RadialBarChart>
        <div className="absolute inset-0 flex items-end justify-center pb-2">
          <span className="text-2xl font-bold" style={{ color }}>
            {percentage}%
          </span>
        </div>
      </div>
      <p className="mt-2 text-sm text-gray-600 font-medium">Overall Fairness Score</p>
    </div>
  );
}
