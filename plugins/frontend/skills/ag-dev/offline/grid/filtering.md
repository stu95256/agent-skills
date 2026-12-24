---
product: "AG Grid"
title: "Column Filters"
description: "Column Filters are applied to the React table data at the column level. Use one of the provided column filters or define a custom column filter."
framework: react
version: "37.0.0"
related:
    - title: "Overview"
      url: "https://www.ag-grid.com/react-data-grid/filtering-overview/"
    - title: "Floating Filters"
      url: "https://www.ag-grid.com/react-data-grid/floating-filters/"
    - title: "Custom Filters"
      url: "https://www.ag-grid.com/react-data-grid/filter-custom/"
    - title: "Advanced Filter"
      url: "https://www.ag-grid.com/react-data-grid/filter-advanced/"
    - title: "External Filter"
      url: "https://www.ag-grid.com/react-data-grid/filter-external/"
    - title: "Quick Filter"
      url: "https://www.ag-grid.com/react-data-grid/filter-quick/"
    - title: "Migrating to Filter Handlers"
      url: "https://www.ag-grid.com/react-data-grid/enable-filter-handlers-migration/"
llms: "https://www.ag-grid.com/llms.txt"
---

# Column Filters

Column Filters are filters that are applied to the data at the column level. Many Column Filters can be active at once (e.g. filters set on different columns) and the grid will display rows that pass every column's filter.

Column Filters are accessed in the grid UI either through the [Column Menu](https://www.ag-grid.com/react-data-grid/column-menu/) or the [Tool Panel](https://www.ag-grid.com/react-data-grid/tool-panel/).

[Video](https://www.ag-grid.com/_astro/column-filters.8Zrvp1AA.mp4)

## Column Filter Types

You can use the Provided Filters that come with the grid, or you can build your own [Filter Components](https://www.ag-grid.com/react-data-grid/component-filter/) if you want to customise the filter experience to your application. New apps should set `enableFilterHandlers: true`; see [Filter Component](https://www.ag-grid.com/react-data-grid/component-filter/).

There are five main Provided Filters, plus the Multi Filter. These are as follows:

- [Text Filter](https://www.ag-grid.com/react-data-grid/filter-text/) - A filter for string comparisons.
- [Number Filter](https://www.ag-grid.com/react-data-grid/filter-number/) - A filter for number comparisons.
- [BigInt Filter](https://www.ag-grid.com/react-data-grid/filter-bigint/) - A filter for `bigint` comparisons.
- [Date Filter](https://www.ag-grid.com/react-data-grid/filter-date/) - A filter for date comparisons.
- [Set Filter](https://www.ag-grid.com/react-data-grid/filter-set/)  (Enterprise) - A filter influenced by how filters work in Microsoft Excel.
- [Multi Filter](https://www.ag-grid.com/react-data-grid/filter-multi/)  (Enterprise) - Allows for two filters to be used together (either one of the above Provided Filters or a Custom Filter Component).

A column whose `filter` names no registered filter, such as a misspelt name, logs a warning and uses the default filter, as `filter: true` does.

## Example: Provided Filters

The example below demonstrates the Text, Number, Date and Set Filters, plus the Multi Filter:

- Column **Athlete** has a Text Filter.
- Column **Age** has a Number Filter.
- Column **Date** has a Date Filter.
- Column **Country** has a Set Filter.
- Column **Sport** has a Multi Filter (consisting of a Text Filter and a Set Filter).

#### Provided Filters

```tsx
"use client";

import React, {
  useCallback,
  useMemo,
  useRef,
  useState,
  StrictMode,
} from "react";
import { createRoot } from "react-dom/client";
import { AgGridReact, AgGridProvider } from "ag-grid-react";
import {
  ClientSideRowModelModule,
  ColDef,
  ColGroupDef,
  DateFilterModule,
  GridApi,
  GridOptions,
  IDateFilterParams,
  ModuleRegistry,
  NumberFilterModule,
  RowApiModule,
  TextFilterModule,
  enableDevValidations,
} from "ag-grid-community";
import {
  ColumnMenuModule,
  ContextMenuModule,
  MultiFilterModule,
  SetFilterModule,
} from "ag-grid-enterprise";
import { useFetchJson } from "./useFetchJson";
import type { IOlympicData } from './interfaces';

if (process.env.NODE_ENV !== "production") {
  // Enable extended validations only for development
  enableDevValidations();
}

const modules = [
  ClientSideRowModelModule,
  ColumnMenuModule,
  ContextMenuModule,
  MultiFilterModule,
  SetFilterModule,
  TextFilterModule,
  NumberFilterModule,
  DateFilterModule,
  RowApiModule,
];

const filterParams: IDateFilterParams = {
  comparator: (filterLocalDateAtMidnight: Date, cellValue: string) => {
    const dateAsString = cellValue;
    if (dateAsString == null) return -1;
    const dateParts = dateAsString.split("/");
    const cellDate = new Date(
      Number(dateParts[2]),
      Number(dateParts[1]) - 1,
      Number(dateParts[0]),
    );
    if (filterLocalDateAtMidnight.getTime() === cellDate.getTime()) {
      return 0;
    }
    if (cellDate < filterLocalDateAtMidnight) {
      return -1;
    }
    if (cellDate > filterLocalDateAtMidnight) {
      return 1;
    }
    return 0;
  },
};

const GridExample = () => {
  const containerStyle = useMemo(() => ({ width: "100%", height: "100%" }), []);
  const gridStyle = useMemo(() => ({ height: "100%", width: "100%" }), []);

  const [columnDefs, setColumnDefs] = useState<ColDef[]>([
    { field: "athlete" },
    { field: "age", filter: "agNumberColumnFilter", maxWidth: 100 },
    {
      field: "date",
      filter: "agDateColumnFilter",
      filterParams: filterParams,
    },
    { field: "country", filter: "agSetColumnFilter" },
    { field: "sport", filter: "agMultiColumnFilter" },
    { field: "gold", filter: "agNumberColumnFilter" },
    { field: "silver", filter: "agNumberColumnFilter" },
    { field: "bronze", filter: "agNumberColumnFilter" },
    { field: "total", filter: false },
  ]);
  const defaultColDef = useMemo<ColDef>(() => {
    return {
      flex: 1,
      minWidth: 150,
      filter: "agTextColumnFilter",
      suppressHeaderMenuButton: true,
      suppressHeaderContextMenu: true,
    };
  }, []);

  const { data, loading } = useFetchJson<IOlympicData>(
    "https://www.ag-grid.com/example-assets/olympic-winners.json",
  );

  return (
    <AgGridProvider modules={modules}>
      <div style={containerStyle}>
        <div style={gridStyle}>
          <AgGridReact<IOlympicData>
            rowData={data}
            loading={loading}
            columnDefs={columnDefs}
            defaultColDef={defaultColDef}
          />
        </div>
      </div>
    </AgGridProvider>
  );
};

const root = createRoot(document.getElementById("root")!);
root.render(
  <StrictMode>
    <GridExample />
  </StrictMode>,
);
```

Uses: `ag-grid-react`, `ag-grid-community`, `ag-grid-enterprise` · `AgGridReact` · `ClientSideRowModelModule`, `ColumnMenuModule`, `ContextMenuModule`, `MultiFilterModule`, `SetFilterModule`, `TextFilterModule`, `NumberFilterModule`, `DateFilterModule`, `RowApiModule`

[Live example: Provided Filters](https://www.ag-grid.com/examples/filtering/provided-filters/reactFunctionalTs/)

## Relation to Quick Filter and External Filter

Column Filters work independently of [Quick Filter](https://www.ag-grid.com/react-data-grid/filter-quick/) and [External Filter](https://www.ag-grid.com/react-data-grid/filter-external/). If Quick Filter and / or an external filter are applied along with a Column Filter, each filter type is considered and the row will only show if it passes all three types.

Column Filters are tied to a specific column. Quick Filter and external filter are not tied to any particular column. This section of the documentation talks about Column Filters only. For Quick Filter and external filter, click the links above to learn more.
