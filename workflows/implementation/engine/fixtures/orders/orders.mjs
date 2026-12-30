// Project convention: the data source exposes {items: [{id, status}]}.
export function orders(api, filters, table, page, response) {
  const rows = response[api.collection]
  let selected = filters.initial
  function view() {
    const matches = rows.filter(row => selected === filters.all || row[api.field] === selected)
    return { selected, text: matches.map(row => row.id).join(', ') || table.empty }
  }
  return {
    view,
    select(status) { selected = status },
    clear() {
      if (page.action === 'reset') selected = filters.all
      return view()
    }
  }
}
