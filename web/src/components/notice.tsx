/** Empty, error and waiting states: one icon, one line of what, one line of what to do. */
export function Notice({
  icon,
  title,
  children,
  alert = false,
}: {
  icon: React.ReactNode;
  title: string;
  children?: React.ReactNode;
  alert?: boolean;
}) {
  return (
    <div role={alert ? "alert" : undefined} className="flex max-w-sm flex-col items-center gap-2 p-6 text-center">
      <span aria-hidden className="text-canvas-foreground mb-1 [&_svg]:size-8 [&_svg]:stroke-[1.5]">
        {icon}
      </span>
      <h2 className="text-foreground text-base font-semibold">{title}</h2>
      <div className="text-canvas-foreground space-y-3 leading-relaxed">{children}</div>
    </div>
  );
}
