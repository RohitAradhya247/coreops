export interface TableColumn {
  key: string;
  label: string;
  numeric?: boolean;
}

export interface TableData {
  columns: TableColumn[];
  /** Cells are already formatted strings (exact money, rates with n). */
  rows: Record<string, string>[];
}

/** A plain, scrollable table: the accessible view of every chart. */
export function DataTable({ caption, table }: { caption: string; table: TableData }) {
  return (
    <div
      className="max-h-96 overflow-auto rounded-control border border-rule bg-surface"
      tabIndex={0}
      role="region"
      aria-label={`${caption}: table`}
    >
      <table className="w-full border-collapse text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="sticky top-0 bg-surface">
          <tr>
            {table.columns.map((c) => (
              <th
                key={c.key}
                scope="col"
                className={`border-b border-rule px-3 py-2 font-semibold text-ink ${c.numeric ? "text-right" : "text-left"}`}
              >
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {table.rows.map((row, i) => (
            <tr key={i} className="odd:bg-paper/60">
              {table.columns.map((c, j) =>
                j === 0 ? (
                  <th
                    key={c.key}
                    scope="row"
                    className="px-3 py-1.5 text-left font-normal text-ink"
                  >
                    {row[c.key]}
                  </th>
                ) : (
                  <td
                    key={c.key}
                    className={`px-3 py-1.5 text-ink-secondary ${c.numeric ? "text-right" : "text-left"}`}
                  >
                    {row[c.key]}
                  </td>
                ),
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
