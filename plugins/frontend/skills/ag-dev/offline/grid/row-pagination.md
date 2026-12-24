---
product: "AG Grid"
title: "Row Pagination"
description: "Paginate rows to remove vertical scrolling in your React Data Grid. Pagination is supported in all row models. Customise pagination and pagination controls."
framework: react
version: "37.0.0"
related:
    - title: "Row Data"
      url: "https://www.ag-grid.com/react-data-grid/row-ids/"
    - title: "Row Sorting"
      url: "https://www.ag-grid.com/react-data-grid/row-sorting/"
    - title: "Row Numbers"
      url: "https://www.ag-grid.com/react-data-grid/row-numbers/"
    - title: "Row Spanning"
      url: "https://www.ag-grid.com/react-data-grid/row-spanning/"
    - title: "Row Pinning"
      url: "https://www.ag-grid.com/react-data-grid/row-pinning/"
    - title: "Row Height"
      url: "https://www.ag-grid.com/react-data-grid/row-height/"
    - title: "Styling Rows"
      url: "https://www.ag-grid.com/react-data-grid/row-styles/"
    - title: "Accessing Rows"
      url: "https://www.ag-grid.com/react-data-grid/accessing-data/"
    - title: "Row Dragging"
      url: "https://www.ag-grid.com/react-data-grid/row-dragging/"
    - title: "Full Width Rows"
      url: "https://www.ag-grid.com/react-data-grid/full-width-rows/"
llms: "https://www.ag-grid.com/llms.txt"
---

# Row Pagination

Pagination allows the grid to paginate rows, removing the need for a vertical scroll to view more data.

To enable pagination set the grid property `pagination=true`.

#### Client Paging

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
  GridApi,
  GridOptions,
  ModuleRegistry,
  PaginationModule,
  enableDevValidations,
} from "ag-grid-community";
import { useFetchJson } from "./useFetchJson";
import type { IOlympicData } from './interfaces';

if (process.env.NODE_ENV !== "production") {
  // Enable extended validations only for development
  enableDevValidations();
}

const modules = [PaginationModule, ClientSideRowModelModule];

const GridExample = () => {
  const containerStyle = useMemo(() => ({ width: "100%", height: "100%" }), []);
  const gridStyle = useMemo(() => ({ height: "100%", width: "100%" }), []);

  const [columnDefs, setColumnDefs] = useState<ColDef[]>([
    {
      field: "athlete",
      minWidth: 170,
    },
    { field: "age" },
    { field: "country" },
    { field: "date" },
    { field: "total" },
  ]);
  const defaultColDef = useMemo<ColDef>(() => {
    return {
      flex: 1,
      minWidth: 100,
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
            pagination={true}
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

Uses: `ag-grid-react`, `ag-grid-community` · `AgGridReact` · `PaginationModule`, `ClientSideRowModelModule`

[Live example: Client Paging](https://www.ag-grid.com/examples/row-pagination/client-paging/reactFunctionalTs/)

## Supported Row Models

Pagination in AG Grid is supported in [all the different row models](https://www.ag-grid.com/react-data-grid/row-models/). The [Client-Side Row Model](https://www.ag-grid.com/react-data-grid/row-models/#client-side) (the default row model) is used for the examples on this page.

To see the specifics of pagination on the other row models check the relevant documentation for [Infinite Row Model](https://www.ag-grid.com/react-data-grid/infinite-scrolling/#pagination), [Viewport Row Model](https://www.ag-grid.com/react-data-grid/viewport/#example-viewport-with-pagination) and [Server-Side Row Model](https://www.ag-grid.com/react-data-grid/server-side-model-pagination/).

## Styling the Pagination Panel

The height of the pagination panel defaults to the grid row height. Use the `paginationPanelHeight` [theme parameter](https://www.ag-grid.com/react-data-grid/theming-parameters/) to change the height.

The pagination panel can be styled with CSS, use the class `ag-paging-panel` to target the pagination panel. Use browser developer tools to find class names for specific elements within the pagination panel.

## Pagination Panel Layout

The pagination panel is composed of built-in components that can be individually reordered or hidden via the `paginationPanels` grid option:

- `pageSize` — the page size selector dropdown.
- `rowSummary` — the row range summary (e.g. `1 to 10 of 50`).
- `pageSummary` — navigation buttons (first, previous, next, last) with an editable page number input for direct page navigation. Use `{ type: 'pageSummary', suppressPageInput: true }` to show a read-only page number instead.
- `pageNumbers` — numbered page buttons for direct navigation, with ellipses for large page counts (e.g. `1 … 9 10 11 … 51`). Opt-in: not included in the default panels.

The default order is: `['pageSize', 'rowSummary', 'pageSummary']`.

See [Example: Customising Pagination](https://www.ag-grid.com/react-data-grid/row-pagination/#example-customising-pagination) for a live demonstration of reordering the pagination panels.

```js
// Render the page navigation first, then the row summary, then the page size selector
const paginationPanels = ['pageSummary', 'rowSummary', 'pageSize'];
```

> **Note**
>
> When a panel is omitted from `paginationPanels`, its accessibility announcements are also omitted.

### Suppressing the Page Input

To disable the editable page input and show a read-only page number instead, use the object form of the `pageSummary` entry with `suppressPageInput: true`:

```js
paginationPanels: [
    'rowSummary',
    { type: 'pageSummary', suppressPageInput: true },
    'pageSize',
]
```

## Pagination Accessibility

The pagination panel is rendered as a `nav` landmark so screen reader users can find it from the landmarks list. Its accessible name defaults to "Grid pagination" and comes from the `ariaPaginationPanelLabel` locale key. Landmark names should be unique, so when a page contains more than one paginated grid, give each grid its own label using [Localisation](https://www.ag-grid.com/react-data-grid/localisation/):

```js
localeText: {
    ariaPaginationPanelLabel: 'Orders pagination',
},
```

For [Master / Detail](https://www.ag-grid.com/react-data-grid/master-detail/), use a `detailCellRendererParams` callback to provide a distinct `localeText.ariaPaginationPanelLabel` for each detail grid, see [Dynamic Definitions](https://www.ag-grid.com/react-data-grid/master-detail-grids/#dynamic-definitions).

Screen readers also receive the following from the pagination panel:

- The page size selector is described as "Changing the page size updates the rows shown in the grid" (`ariaPageSizeSelectorDescription`). Changing the page size does not move focus.
- Row range changes are announced as "Showing records 1 to 10 of 50" (`ariaPaginationRowSummary`). When the total row count is unknown, "Showing records 1 to 10, total unknown" (`ariaPaginationRowSummaryUnknownTotal`) is announced instead, or "Loading records from 1" (`ariaPaginationRowSummaryLoading`) while the page is loading. The page is announced as "Page 1 of 5" (`ariaPaginationPageSummary`), or without a total, e.g. "Page 1" (`ariaPaginationPageSummaryUnknownTotal`), when the total is unknown. Announcements made together are joined with the `ariaAnnouncementSeparator` locale key.
- The visible row summary, e.g. "1 to 10 of 50", comes from the `paginationRowSummary` locale key, or `paginationRowSummaryUnknownTotal` when the total row count is unknown, so a translation can phrase it in its own word order.
- The page number input is labelled "Page number, 1 of 5" (`ariaPaginationPageInputLabel`), or "Page number, 1" (`ariaPaginationPageInputLabelUnknownTotal`) when the total is unknown.
- The visible page summary, e.g. "Page 1 of 5", comes from the `paginationPageSummary` locale key, or `paginationPageSummaryUnknownTotal` when the total is unknown.

## Number Formats

The numbers within the Paging Toolbar can be formatted in two ways:

- For thousand and decimal separator changes, customise [Localisation](https://www.ag-grid.com/react-data-grid/localisation/).
- For full control over each number's rendering, use the `paginationNumberFormatter` callback — see [Example: Customising Pagination](https://www.ag-grid.com/react-data-grid/row-pagination/#example-customising-pagination).

## Example: Auto Page Size

If you set `paginationAutoPageSize=true` the grid will automatically show as many rows in each page as it can fit. This is demonstrated below. Note if you resize the display area of the grid, the page size automatically changes. To view this, open the example up in a new tab and resize your browser.

#### Auto Page Size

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
  GridApi,
  GridOptions,
  ModuleRegistry,
  PaginationModule,
  enableDevValidations,
} from "ag-grid-community";
import { useFetchJson } from "./useFetchJson";
import type { IOlympicData } from './interfaces';

if (process.env.NODE_ENV !== "production") {
  // Enable extended validations only for development
  enableDevValidations();
}

const modules = [PaginationModule, ClientSideRowModelModule];

const GridExample = () => {
  const containerStyle = useMemo(() => ({ width: "100%", height: "100%" }), []);
  const gridStyle = useMemo(() => ({ height: "100%", width: "100%" }), []);

  const [columnDefs, setColumnDefs] = useState<ColDef[]>([
    {
      field: "athlete",
      minWidth: 170,
    },
    { field: "age" },
    { field: "country" },
    { field: "date" },
    { field: "total" },
  ]);
  const defaultColDef = useMemo<ColDef>(() => {
    return {
      flex: 1,
      minWidth: 100,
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
            paginationAutoPageSize={true}
            pagination={true}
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

Uses: `ag-grid-react`, `ag-grid-community` · `AgGridReact` · `PaginationModule`, `ClientSideRowModelModule`

[Live example: Auto Page Size](https://www.ag-grid.com/examples/row-pagination/auto-page-size/reactFunctionalTs/)

> **Note**
>
> Each pagination page must have the same number of rows. If you use `paginationAutoPageSize` with auto row height or dynamic row height via the [getRowHeight()](https://www.ag-grid.com/react-data-grid/row-height/#getrowheight-callback) callback, the page height will be calculated using the default row height and not the actual row heights. Therefore the rows will not fit perfectly into the page if these features are mixed.

> **Note**
>
> When `paginationAutoPageSize` is used, the grid will not show the page size dropdown selector in the pagination panel, and the option `paginationPageSizeSelector` will be ignored.

## Example: Customising Pagination

In this example the default pagination settings are changed. Note the following:

- `paginationPageSizeSelector` is set to `[200, 500, 1000]`
- `paginationPageSize` is set to `500`
- `paginationPanels` is set to `[{ type: 'pageSummary', suppressPageInput: true }, 'rowSummary', 'pageSize']` to reorder the pagination controls and suppress the page number input.
- The numbers in the pagination panel are formatted differently using the grid callback `paginationNumberFormatter` and putting the numbers into square brackets i.e. [x].
- `api.paginationGoToPage(4)` is called to go to page 4 (0 based, so the 5th page)

#### Custom Paging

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
  FirstDataRenderedEvent,
  GridApi,
  GridOptions,
  ModuleRegistry,
  PaginationModule,
  PaginationNumberFormatter,
  PaginationNumberFormatterParams,
  PaginationPanel,
  enableDevValidations,
} from "ag-grid-community";
import "./styles.css";
import { useFetchJson } from "./useFetchJson";
import type { IOlympicData } from './interfaces';

if (process.env.NODE_ENV !== "production") {
  // Enable extended validations only for development
  enableDevValidations();
}

const modules = [PaginationModule, ClientSideRowModelModule];

const GridExample = () => {
  const containerStyle = useMemo(() => ({ width: "100%", height: "100%" }), []);
  const gridStyle = useMemo(() => ({ height: "100%", width: "100%" }), []);

  const [columnDefs, setColumnDefs] = useState<ColDef[]>([
    {
      field: "athlete",
      minWidth: 170,
    },
    { field: "age" },
    { field: "country" },
    { field: "date" },
    { field: "total" },
  ]);
  const defaultColDef = useMemo<ColDef>(() => {
    return {
      flex: 1,
      minWidth: 100,
    };
  }, []);
  const paginationPageSizeSelector = useMemo<number[] | boolean>(() => {
    return [200, 500, 1000];
  }, []);
  const paginationPanels = useMemo<PaginationPanel[]>(() => {
    return [
      { type: "pageSummary", suppressPageInput: true },
      "rowSummary",
      "pageSize",
    ];
  }, []);
  const paginationNumberFormatter = useCallback<PaginationNumberFormatter>(
    (params: PaginationNumberFormatterParams) => {
      return "[" + params.value.toLocaleString() + "]";
    },
    [],
  );

  const { data, loading } = useFetchJson<IOlympicData>(
    "https://www.ag-grid.com/example-assets/olympic-winners.json",
  );

  const onFirstDataRendered = useCallback((params: FirstDataRenderedEvent) => {
    params.api.paginationGoToPage(4);
  }, []);

  return (
    <AgGridProvider modules={modules}>
      <div style={containerStyle}>
        <div className="example-wrapper">
          <div style={gridStyle}>
            <AgGridReact<IOlympicData>
              rowData={data}
              loading={loading}
              columnDefs={columnDefs}
              defaultColDef={defaultColDef}
              pagination={true}
              paginationPageSize={500}
              paginationPageSizeSelector={paginationPageSizeSelector}
              paginationPanels={paginationPanels}
              paginationNumberFormatter={paginationNumberFormatter}
              onFirstDataRendered={onFirstDataRendered}
            />
          </div>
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

Uses: `ag-grid-react`, `ag-grid-community` · `AgGridReact` · `PaginationModule`, `ClientSideRowModelModule`

[Live example: Custom Paging](https://www.ag-grid.com/examples/row-pagination/custom-paging/reactFunctionalTs/)

## Example: Page Number Navigation

The `pageNumbers` panel renders a numbered button for each page, letting users jump straight to one. It is opt-in: register `PaginationPageNumbersModule` and add the panel to `paginationPanels`:

```js
import { PaginationPageNumbersModule } from 'ag-grid-community';

ModuleRegistry.registerModules([ PaginationModule, PaginationPageNumbersModule ]);

const gridOptions = {
    paginationPanels: ['pageNumbers']
}
```

The example below demonstrates page number navigation:

#### Page Number Navigation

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
  FirstDataRenderedEvent,
  GridApi,
  GridOptions,
  ModuleRegistry,
  PaginationModule,
  PaginationPageNumbersModule,
  PaginationPanel,
  ValidationModule,
  enableDevValidations,
} from "ag-grid-community";
import { useFetchJson } from "./useFetchJson";
import type { IOlympicData } from './interfaces';

if (process.env.NODE_ENV !== "production") {
  // Enable extended validations only for development
  enableDevValidations();
}

const modules = [
  PaginationModule,
  PaginationPageNumbersModule,
  ClientSideRowModelModule,
  ...(process.env.NODE_ENV !== "production" ? [ValidationModule] : []),
];

const GridExample = () => {
  const containerStyle = useMemo(() => ({ width: "100%", height: "100%" }), []);
  const gridStyle = useMemo(() => ({ height: "100%", width: "100%" }), []);

  const [columnDefs, setColumnDefs] = useState<ColDef[]>([
    { field: "athlete", minWidth: 170 },
    { field: "age" },
    { field: "country" },
    { field: "date" },
    { field: "total" },
  ]);
  const defaultColDef = useMemo<ColDef>(() => {
    return {
      flex: 1,
      minWidth: 100,
    };
  }, []);
  const paginationPageSizeSelector = useMemo<number[] | boolean>(() => {
    return [50, 100, 200];
  }, []);
  const paginationPanels = useMemo<PaginationPanel[]>(() => {
    return ["rowSummary", "pageNumbers", "pageSize"];
  }, []);

  const { data, loading } = useFetchJson<IOlympicData>(
    "https://www.ag-grid.com/example-assets/olympic-winners.json",
  );

  const onFirstDataRendered = useCallback((params: FirstDataRenderedEvent) => {
    params.api.paginationGoToPage(9);
  }, []);

  return (
    <AgGridProvider modules={modules}>
      <div style={containerStyle}>
        <div style={gridStyle}>
          <AgGridReact<IOlympicData>
            rowData={data}
            loading={loading}
            columnDefs={columnDefs}
            defaultColDef={defaultColDef}
            pagination={true}
            paginationPageSize={100}
            paginationPageSizeSelector={paginationPageSizeSelector}
            paginationPanels={paginationPanels}
            onFirstDataRendered={onFirstDataRendered}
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

[Live example: Page Number Navigation](https://www.ag-grid.com/examples/row-pagination/page-numbers/reactFunctionalTs/)

## Example: Custom Pagination Controls

If you set `suppressPaginationPanel=true`, the grid will not show the standard navigation controls for pagination. This is useful if you want to provide your own navigation controls.

In the example below you can see how this works. Note that we are listening to `onPaginationChanged` to update the information about the current pagination status. We also call methods on the pagination API to change the pagination state.

The example also shows how the grid handles the case where the requested page doesn't exist. In this case, when the users requests page 50, the grid will show the last page (page 18 in this example).

A list of the API methods and events can be found in the [Pagination API section](https://www.ag-grid.com/react-data-grid/row-pagination/#pagination-api).

The example also sets property `suppressScrollOnNewData=true`, which tells the grid to NOT scroll to the top when the page changes.

#### Custom Controls

```tsx
("use client");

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
  GridApi,
  GridOptions,
  ModuleRegistry,
  PaginationModule,
  enableDevValidations,
} from "ag-grid-community";
import "./styles.css";
import { useFetchJson } from "./useFetchJson";
import type { IOlympicData } from './interfaces';

if (process.env.NODE_ENV !== "production") {
  // Enable extended validations only for development
  enableDevValidations();
}

const modules = [PaginationModule, ClientSideRowModelModule];

function setText(selector: string, text: any) {
  (document.querySelector(selector) as any).innerHTML = text;
}

function setLastButtonDisabled(disabled: boolean) {
  (document.querySelector("#btLast") as any).disabled = disabled;
}

const GridExample = () => {
  const gridRef = useRef<AgGridReact<IOlympicData>>(null);
  const containerStyle = useMemo(() => ({ width: "100%", height: "100%" }), []);
  const gridStyle = useMemo(() => ({ height: "100%", width: "100%" }), []);

  const [columnDefs, setColumnDefs] = useState<ColDef[]>([
    {
      field: "athlete",
      minWidth: 170,
    },
    { field: "age" },
    { field: "country" },
    { field: "date" },
    { field: "total" },
  ]);
  const defaultColDef = useMemo<ColDef>(() => {
    return {
      flex: 1,
      minWidth: 100,
    };
  }, []);
  const paginationPageSizeSelector = useMemo<number[] | boolean>(() => {
    return [100, 500, 1000];
  }, []);

  const { data, loading } = useFetchJson<IOlympicData>(
    "https://www.ag-grid.com/example-assets/olympic-winners.json",
  );

  const onPaginationChanged = useCallback(() => {
    console.log("onPaginationPageLoaded");
    // Workaround for bug in events order
    if (gridRef.current!.api!) {
      setText(
        "#lbLastPageFound",
        gridRef.current!.api.paginationIsLastPageFound(),
      );
      setText("#lbPageSize", gridRef.current!.api.paginationGetPageSize());
      // we +1 to current page, as pages are zero based
      setText(
        "#lbCurrentPage",
        gridRef.current!.api.paginationGetCurrentPage() + 1,
      );
      setText("#lbTotalPages", gridRef.current!.api.paginationGetTotalPages());
      setLastButtonDisabled(!gridRef.current!.api.paginationIsLastPageFound());
    }
  }, []);

  const onBtFirst = useCallback(() => {
    gridRef.current!.api.paginationGoToFirstPage();
  }, []);

  const onBtLast = useCallback(() => {
    gridRef.current!.api.paginationGoToLastPage();
  }, []);

  const onBtNext = useCallback(() => {
    gridRef.current!.api.paginationGoToNextPage();
  }, []);

  const onBtPrevious = useCallback(() => {
    gridRef.current!.api.paginationGoToPreviousPage();
  }, []);

  const onBtPageFive = useCallback(() => {
    // we say page 4, as the first page is zero
    gridRef.current!.api.paginationGoToPage(4);
  }, []);

  const onBtPageFifty = useCallback(() => {
    // we say page 49, as the first page is zero
    gridRef.current!.api.paginationGoToPage(49);
  }, []);

  return (
    <AgGridProvider modules={modules}>
      <div style={containerStyle}>
        <div className="example-wrapper">
          <div className="example-header">
            <div className="example-controls">
              <div className="controls-row">
                <button onClick={onBtFirst}>To First</button>
                <button onClick={onBtLast} id="btLast">
                  To Last
                </button>
                <button onClick={onBtPrevious}>To Previous</button>
                <button onClick={onBtNext}>To Next</button>
                <button onClick={onBtPageFive}>To Page 5</button>
                <button onClick={onBtPageFifty}>To Page 50</button>
              </div>
            </div>

            <div style={{ marginTop: "6px" }}>
              <span className="label">Last Page Found:</span>
              <span className="value" id="lbLastPageFound">
                -
              </span>
              <span className="label">Page Size:</span>
              <span className="value" id="lbPageSize">
                -
              </span>
              <span className="label">Total Pages:</span>
              <span className="value" id="lbTotalPages">
                -
              </span>
              <span className="label">Current Page:</span>
              <span className="value" id="lbCurrentPage">
                -
              </span>
            </div>
          </div>

          <div style={gridStyle}>
            <AgGridReact<IOlympicData>
              ref={gridRef}

              rowData={data}
              loading={loading}
              columnDefs={columnDefs}
              defaultColDef={defaultColDef}
              paginationPageSize={500}
              paginationPageSizeSelector={paginationPageSizeSelector}
              pagination={true}
              suppressPaginationPanel={true}
              suppressScrollOnNewData={true}
              onPaginationChanged={onPaginationChanged}
            />
          </div>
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

Uses: `ag-grid-react`, `ag-grid-community` · `AgGridReact` · `PaginationModule`, `ClientSideRowModelModule`

[Live example: Custom Controls](https://www.ag-grid.com/examples/row-pagination/custom-controls/reactFunctionalTs/)

## Pagination & Child Rows

Both [Row Grouping](https://www.ag-grid.com/react-data-grid/grouping/) and [Master Detail](https://www.ag-grid.com/react-data-grid/master-detail/) have rows that expand. When this happens, consideration needs to be given as to how this impacts the number of rows on the page. There are two modes of operation that can be used depending on what your application requirements.

### Mode 1: Paginate Only Top Level Rows

The first mode is the default. The rows are split according to the top level rows. For example if row grouping with a page size of 10, then each page will contain 10 top level groups. When expanding a group with this mode, all children for that group, along with the 10 original groups for that page, will get displayed in one page. This will result in a page size greater than the initial page size of 10 rows.

This mode is typically best suited for Row Grouping as children are always displayed alongside the parent group. It is also typically best for Master Detail, as detail rows (that typically contain detail tables) will always appear below their master rows.

In the example below, note the following:

- Each page will always contain exactly 10 groups.
- Expanding a group will not push rows to the next page.

#### Grouping Normal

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
  GridApi,
  GridOptions,
  ModuleRegistry,
  PaginationModule,
  enableDevValidations,
} from "ag-grid-community";
import { RowGroupingModule } from "ag-grid-enterprise";
import { useFetchJson } from "./useFetchJson";
import type { IOlympicData } from './interfaces';

if (process.env.NODE_ENV !== "production") {
  // Enable extended validations only for development
  enableDevValidations();
}

const modules = [PaginationModule, ClientSideRowModelModule, RowGroupingModule];

const GridExample = () => {
  const containerStyle = useMemo(() => ({ width: "100%", height: "100%" }), []);
  const gridStyle = useMemo(() => ({ height: "100%", width: "100%" }), []);

  const [columnDefs, setColumnDefs] = useState<ColDef[]>([
    { field: "athlete" },
    { field: "age" },
    { field: "country", rowGroup: true },
    { field: "year", rowGroup: true },
    { field: "date" },
    { field: "sport", rowGroup: true },
    { field: "gold" },
    { field: "silver" },
    { field: "bronze" },
    { field: "total" },
  ]);
  const paginationPageSizeSelector = useMemo<number[] | boolean>(() => {
    return [10, 20, 50, 100];
  }, []);
  const defaultColDef = useMemo<ColDef>(() => {
    return {
      flex: 1,
      minWidth: 190,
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
            pagination={true}
            paginationPageSize={10}
            paginationPageSizeSelector={paginationPageSizeSelector}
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

Uses: `ag-grid-react`, `ag-grid-community`, `ag-grid-enterprise` · `AgGridReact` · `PaginationModule`, `ClientSideRowModelModule`, `RowGroupingModule`

[Live example: Grouping Normal](https://www.ag-grid.com/examples/row-pagination/grouping-normal/reactFunctionalTs/)

### Mode 2: Paginate All Rows, Including Children

The second mode paginates all rows, including child rows when Row Grouping and detail rows with Master Detail. For example if row grouping with a page size of 10, then each page will always contain exactly 10 rows, even if it means having children appear on a page after the page containing the parent. This can be particularly confusing if the last row of a page is expanded, as the children will appear on the next page (not visible to the user unless they navigate to the next page).

This mode is typically best if the application never wants to exceed the maximum number of rows in a page past the page size. This can be helpful if designing for touch devices (e.g. tablets) where UX requirements state no scrolls should be visible in the application - paging to a strict page size can guarantee no vertical scrolls will appear.

To enable pagination on all rows, including children, set grid property `paginateChildRows=true`.

In the example below, note the following:

- Each page will always contain exactly 10 rows (not groups).
- Expanding a group will push rows to the next page to limit the total number of rows to 10.

> **Note**
>
> When `paginateChildRows=true` the Grid automatically disables Group Rows Sticky, see: [suppressGroupRowsSticky](https://www.ag-grid.com/react-data-grid/grid-options/#reference-rowGrouping-suppressGroupRowsSticky).

#### Grouping Paginate Child Rows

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
  GridApi,
  GridOptions,
  ModuleRegistry,
  PaginationModule,
  enableDevValidations,
} from "ag-grid-community";
import { RowGroupingModule } from "ag-grid-enterprise";
import { useFetchJson } from "./useFetchJson";
import type { IOlympicData } from './interfaces';

if (process.env.NODE_ENV !== "production") {
  // Enable extended validations only for development
  enableDevValidations();
}

const modules = [PaginationModule, ClientSideRowModelModule, RowGroupingModule];

const GridExample = () => {
  const containerStyle = useMemo(() => ({ width: "100%", height: "100%" }), []);
  const gridStyle = useMemo(() => ({ height: "100%", width: "100%" }), []);

  const [columnDefs, setColumnDefs] = useState<ColDef[]>([
    { field: "athlete" },
    { field: "age" },
    { field: "country", rowGroup: true },
    { field: "year", rowGroup: true },
    { field: "date" },
    { field: "sport", rowGroup: true },
    { field: "gold" },
    { field: "silver" },
    { field: "bronze" },
    { field: "total" },
  ]);
  const paginationPageSizeSelector = useMemo<number[] | boolean>(() => {
    return [10, 20, 50, 100];
  }, []);
  const defaultColDef = useMemo<ColDef>(() => {
    return {
      flex: 1,
      minWidth: 190,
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
            pagination={true}
            paginationPageSize={10}
            paginationPageSizeSelector={paginationPageSizeSelector}
            paginateChildRows={true}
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

Uses: `ag-grid-react`, `ag-grid-community`, `ag-grid-enterprise` · `AgGridReact` · `PaginationModule`, `ClientSideRowModelModule`, `RowGroupingModule`

[Live example: Grouping Paginate Child Rows](https://www.ag-grid.com/examples/row-pagination/grouping-paginate-child-rows/reactFunctionalTs/)

### Fallback to Mode 2

If using either of the following features, the grid will be forced to use the second mode:

- [Hide Open Parents](https://www.ag-grid.com/react-data-grid/grouping-multiple-group-columns/#hiding-expanded-parent-rows)
- [Hiding Parents of Individual Rows](https://www.ag-grid.com/react-data-grid/grouping-data/#hiding-parents-of-individual-rows)

This is because both of these features remove top level rows (group rows and master rows) from the displayed rows, making it impossible to paginate based on the top level rows only.

## Pagination Properties

| Property | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `pagination` | `boolean` |  | `false` | Set whether pagination is enabled. See [Row Pagination](https://www.ag-grid.com/react-data-grid/row-pagination/) for more information. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. |
| `paginationPageSize` | `number` |  | `100` | How many rows to load per page. If `paginationAutoPageSize` is specified, this property is ignored. See [Customising Pagination](https://www.ag-grid.com/react-data-grid/row-pagination/#example-customising-pagination) for more information. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. |
| `paginationPageSizeSelector` | `number[] \| boolean` |  | `true` | Determines if the page size selector is shown in the pagination panel or not. Set to an array of values to show the page size selector with custom list of possible page sizes. Set to `true` to show the page size selector with the default page sizes `[20, 50, 100]`. Set to `false` to hide the page size selector. See [Customising Pagination](https://www.ag-grid.com/react-data-grid/row-pagination/#example-customising-pagination) for more information. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. |
| `paginationPanels` | `PaginationPanel[]` |  |  | Controls which built-in components appear in the pagination panel and in what order. Accepts an array of panel names (`'pageSize'`, `'rowSummary'`, `'pageSummary'`) or config objects. Components render in the order they appear in the array. Omitted components are hidden. An empty array hides the pagination panel entirely. When not set, all three components render in the default order: [`pageSize`, `rowSummary`, `pageSummary`]. Use `{ type: 'pageSummary', suppressPageInput: true }` to render a read-only page summary. See [Pagination Panel Layout](https://www.ag-grid.com/react-data-grid/row-pagination/#pagination-panel-layout) for more information. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. |
| `paginationNumberFormatter` | `PaginationNumberFormatter` |  |  | Allows user to format the numbers in the pagination panel, i.e. 'row count' and 'page number' labels. This is for pagination panel only, to format numbers inside the grid's cells (i.e. your data), then use `valueFormatter` in the column definitions. See [Customising Pagination](https://www.ag-grid.com/react-data-grid/row-pagination/#example-customising-pagination) for more information. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. [Initial](https://www.ag-grid.com/react-data-grid/grid-interface/#initial-grid-options). |
| `paginationAutoPageSize` | `boolean` |  | `false` | Set to `true` so that the number of rows to load per page is automatically adjusted by the grid so each page shows enough rows to just fill the area designated for the grid. If `false`, `paginationPageSize` is used. See [Auto Page Size](https://www.ag-grid.com/react-data-grid/row-pagination/#example-auto-page-size) for more information. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. |
| `paginateChildRows` | `boolean` |  | `false` | Set to `true` to have pages split children of groups when using Row Grouping or detail rows with Master Detail. See [Pagination & Child Rows](https://www.ag-grid.com/react-data-grid/row-pagination/#pagination--child-rows) for more information. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. [Initial](https://www.ag-grid.com/react-data-grid/grid-interface/#initial-grid-options). |
| `suppressPaginationPanel` | `boolean` |  | `false` | If `true`, the default grid controls for navigation are hidden. This is useful if `pagination=true` and you want to provide your own pagination controls. Otherwise, when `pagination=true` the grid automatically shows the necessary controls at the bottom so that the user can navigate through the different pages. See [Custom Pagination Controls](https://www.ag-grid.com/react-data-grid/row-pagination/#example-customising-pagination) for more information. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. |

## Pagination API

> **Note**
>
> The pagination state can be saved and restored as part of [Grid State](https://www.ag-grid.com/react-data-grid/grid-state/).

The following methods comprise the pagination API and are all available from `api`

| Property | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `paginationIsLastPageFound` | `Function` |  |  | Returns `true` when the last page is known; this will always be the case if you are using the Client-Side Row Model for pagination. Returns `false` when the last page is not known; this only happens when using [Infinite Row Model](https://www.ag-grid.com/react-data-grid/infinite-scrolling/). [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. |
| `paginationGetPageSize` | `Function` |  |  | Returns how many rows are being shown per page. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. |
| `paginationGetCurrentPage` | `Function` |  |  | Returns the 0-based index of the page which is showing. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. |
| `paginationGetTotalPages` | `Function` |  |  | Returns the total number of pages. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. |
| `paginationGetRowCount` | `Function` |  |  | Returns the total number of pageable rows, as impacted by `gridOptions.paginateChildRows: true`. It is recommended to instead use `gridApi.getDisplayedRowCount()` if not using pagination, or if `gridOption.paginateChildRows=true`. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. |
| `paginationGoToPage` | `Function` |  |  | Goes to the specified page. If the page requested doesn't exist, it will go to the last page. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. |
| `paginationGoToNextPage` | `Function` |  |  | Navigates to the next page. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. |
| `paginationGoToPreviousPage` | `Function` |  |  | Navigates to the previous page. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. |
| `paginationGoToFirstPage` | `Function` |  |  | Navigates to the first page. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. |
| `paginationGoToLastPage` | `Function` |  |  | Navigates to the last page. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. |

## Pagination Callbacks

| Property | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `paginationNumberFormatter` | `PaginationNumberFormatter` |  |  | Allows user to format the numbers in the pagination panel, i.e. 'row count' and 'page number' labels. This is for pagination panel only, to format numbers inside the grid's cells (i.e. your data), then use `valueFormatter` in the column definitions. [Module](https://www.ag-grid.com/react-data-grid/modules/): `PaginationModule`. [Initial](https://www.ag-grid.com/react-data-grid/grid-interface/#initial-grid-options). |

## Pagination Events

| Property | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `paginationChanged` (React: `onPaginationChanged`) | `PaginationChangedEvent` |  |  | Triggered every time the paging state changes. Some of the most common scenarios for this event to be triggered are:The page size changesThe current shown page is changedNew data is loaded onto the grid |
