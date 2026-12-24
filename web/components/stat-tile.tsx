import { cn } from "cn";

/** A small number with a label under it, for a row of totals. Use inside a <dl>. */
export function StatTile({
  label,
  value,
  highlight = false,
}: {
  label: string;
  value: React.ReactNode;
  highlight?: boolean;
}) {
  return (
    <div
      className={cn(
        "flex flex-col-reverse rounded-md p-2.5 text-center",
        highlight ? "bg-amber-50 text-amber-800" : "bg-zinc-50"
      )}
    >
      <dt className={cn("text-xs", !highlight && "text-muted-foreground")}>{label}</dt>
      <dd className="text-xl font-semibold">{value}</dd>
    </div>
  );
}
