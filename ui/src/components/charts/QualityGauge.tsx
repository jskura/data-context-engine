export default function QualityGauge({ value, size = 120 }: { value: number; size?: number }) {
  const clamped = Math.max(0, Math.min(100, value));
  const radius = size / 2 - 10;
  const circumference = Math.PI * radius; // semicircle
  const offset = circumference - (clamped / 100) * circumference;

  const color = clamped < 40 ? '#EF4444' : clamped < 70 ? '#EAB308' : '#22C55E';

  return (
    <div className="inline-flex flex-col items-center">
      <svg width={size} height={size / 2 + 16} viewBox={`0 0 ${size} ${size / 2 + 16}`}>
        {/* Background arc */}
        <path
          d={`M 10,${size / 2 + 6} A ${radius},${radius} 0 0 1 ${size - 10},${size / 2 + 6}`}
          fill="none"
          stroke="var(--bg-card)"
          strokeWidth="8"
          strokeLinecap="round"
        />
        {/* Value arc */}
        <path
          d={`M 10,${size / 2 + 6} A ${radius},${radius} 0 0 1 ${size - 10},${size / 2 + 6}`}
          fill="none"
          stroke={color}
          strokeWidth="8"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          style={{ transition: 'stroke-dashoffset 0.5s ease' }}
        />
        {/* Center number */}
        <text
          x={size / 2}
          y={size / 2}
          textAnchor="middle"
          fill="var(--text-primary)"
          fontSize={size / 4}
          fontWeight="bold"
          fontFamily="monospace"
        >
          {Math.round(clamped)}
        </text>
      </svg>
    </div>
  );
}
