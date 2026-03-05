interface Props {
  message: string;
  variant: "pii" | "stale" | "quality" | "info";
}

const VARIANT_STYLES = {
  pii: { bg: "bg-red-50", text: "text-red-700", icon: "\u25B2" },
  stale: { bg: "bg-amber-50", text: "text-amber-700", icon: "\u25B2" },
  quality: { bg: "bg-amber-50", text: "text-amber-700", icon: "\u25B2" },
  info: { bg: "bg-blue-50", text: "text-blue-700", icon: "\u2139" },
};

export function WarningBanner({ message, variant }: Props) {
  const style = VARIANT_STYLES[variant];
  return (
    <div
      className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded text-[11px] ${style.bg} ${style.text}`}
    >
      <span>{style.icon}</span>
      <span>{message}</span>
    </div>
  );
}
