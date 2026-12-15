export function CodeBlock({ children, label }: { children: string; label?: string }) {
  return (
    <div className="overflow-hidden rounded-2xl border bg-[#0d1017] text-[13px] text-white/90">
      {label && <div className="border-b border-white/10 px-4 py-2 text-xs text-white/50">{label}</div>}
      <pre className="overflow-x-auto p-4 leading-relaxed"><code>{children.trim()}</code></pre>
    </div>
  );
}
