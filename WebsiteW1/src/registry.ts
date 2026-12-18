// Match telemetry identifiers within their category. Never guess between
// ambiguous aliases, e.g. a face, a portrait and a sticker of the same bee.
type Entry = {key: string; name: string; aliases?: (string | null)[]};
const normalize = (s: string) => s.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
export function resolver(rows: Entry[]) {
  const keys = new Set(rows.map(r => r.key));
  const names = new Map<string, string | null>();
  for (const row of rows) {
    const prefix = row.key.split(":")[0] + ":";
    for (const name of [row.name, ...(row.aliases || [])]) {
      if (!name || !normalize(name)) continue;
      const id = prefix + normalize(name);
      names.set(id, names.has(id) && names.get(id) !== row.key ? null : row.key);
    }
  }
  return (key: string) => {
    if (keys.has(key)) return key;
    const i = key.indexOf(":") + 1;
    return names.get(key.slice(0, i) + normalize(key.slice(i))) ?? key;
  };
}
