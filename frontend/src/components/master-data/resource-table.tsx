import { EmptyState } from "@/components/feedback/empty-state";
import type { ResourceItem } from "@/lib/app-context";

export function ResourceTable({
  columns,
  emptyMessage,
  items,
}: {
  columns: Array<{ label: string; value: (item: ResourceItem) => React.ReactNode }>;
  emptyMessage: string;
  items: ResourceItem[];
}) {
  return (
    <section className="panel data-table-wrap" aria-label="Existing records">
      {items.length ? (
        <table className="data-table">
          <thead>
            <tr>
              {columns.map((column) => (
                <th key={column.label} scope="col">
                  {column.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.id}>
                {columns.map((column) => (
                  <td key={column.label}>{column.value(item)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <EmptyState description={emptyMessage} title="No records yet." />
      )}
    </section>
  );
}

export function ActiveState({ active }: { active: boolean }) {
  return <span className="data-chip">{active ? "Active" : "Inactive"}</span>;
}
