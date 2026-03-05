interface Props {
  status: "online" | "stale" | "offline";
}

export function StatusIndicator({ status }: Props) {
  const color = {
    online: "bg-green-600",
    stale: "bg-yellow-600",
    offline: "bg-red-600",
  }[status];

  const label = {
    online: "Connected",
    stale: "Using cached data",
    offline: "Offline",
  }[status];

  return (
    <span
      className={`inline-block w-2.5 h-2.5 rounded-full ${color}`}
      title={label}
    />
  );
}
