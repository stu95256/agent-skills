---
product: "AG Grid"
title: "Cell Components"
description: "Component cell renderers allow images, buttons, and hyperlinks to be added to React Table Cells. Use a provided cell renderer or create a custom cell renderer."
framework: react
version: "37.0.0"
related:
    - title: "Getting Values"
      url: "https://www.ag-grid.com/react-data-grid/value-getters/"
    - title: "Text Formatting"
      url: "https://www.ag-grid.com/react-data-grid/value-formatters/"
    - title: "Cell Data Types"
      url: "https://www.ag-grid.com/react-data-grid/cell-data-types/"
llms: "https://www.ag-grid.com/llms.txt"
---

# Cell Components

Custom HTML / DOM inside Cells is achieved using Cell Components. Create Custom Cell Components to have any HTML markup in a cell. The grid comes with some Provided Cell Components for common grid tasks.

The example below shows adding images, hyperlinks, and buttons to a cell using Custom Cell Components. The custom button logs to the developer console when clicked.

#### Simple Cell Renderer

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
  CellStyleModule,
  ClientSideRowModelModule,
  ColDef,
  ColGroupDef,
  GridApi,
  GridOptions,
  ModuleRegistry,
  enableDevValidations,
} from "ag-grid-community";
import "./styles.css";
import CompanyLogoRenderer from "./companyLogoRenderer.tsx";
import CompanyRenderer from "./companyRenderer.tsx";
import CustomButtonComponent from "./customButtonComponent.tsx";
import MissionResultRenderer from "./missionResultRenderer.tsx";
import PriceRenderer from "./priceRenderer.tsx";
import { useFetchJson } from "./useFetchJson";

if (process.env.NODE_ENV !== "production") {
  // Enable extended validations only for development
  enableDevValidations();
}

const modules = [CellStyleModule, ClientSideRowModelModule];

interface IRow {
  company: string;
  website: string;
  revenue: number;
  hardware: boolean;
}

const GridExample = () => {
  const containerStyle = useMemo(() => ({ width: "100%", height: "100%" }), []);
  const gridStyle = useMemo(() => ({ height: "100%", width: "100%" }), []);

  const defaultColDef = useMemo<ColDef>(() => {
    return {
      flex: 10,
    };
  }, []);
  const [columnDefs, setColumnDefs] = useState<ColDef[]>([
    {
      field: "company",
      flex: 6,
    },
    {
      field: "website",
      cellRenderer: CompanyRenderer,
    },
    {
      headerName: "Logo",
      field: "company",
      cellRenderer: CompanyLogoRenderer,
      cellClass: "logoCell",
      minWidth: 100,
    },
    {
      field: "revenue",
      cellRenderer: PriceRenderer,
      flex: 8,
    },
    {
      field: "hardware",
      cellRenderer: MissionResultRenderer,
      flex: 8,
    },
    {
      colId: "actions",
      headerName: "Actions",
      cellRenderer: CustomButtonComponent,
      minWidth: 160,
    },
  ]);

  const { data, loading } = useFetchJson<IRow>(
    "https://www.ag-grid.com/example-assets/small-company-data.json",
  );

  return (
    <AgGridProvider modules={modules}>
      <div style={containerStyle}>
        <div style={gridStyle}>
          <AgGridReact<IRow>
            rowData={data}
            loading={loading}
            defaultColDef={defaultColDef}
            columnDefs={columnDefs}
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

Uses: `ag-grid-react`, `ag-grid-community` · `AgGridReact` · `CellStyleModule`, `ClientSideRowModelModule`

[Live example: Simple Cell Renderer](https://www.ag-grid.com/examples/component-cell-renderer/cell-renderer-summary/reactFunctionalTs/)

## Provided Components

The grid comes with some built in Cell Components that cover some common cell rendering requirements.

- [Group Cell Component](https://www.ag-grid.com/react-data-grid/grouping-single-group-column/#cell-component): For showing group details with expand and collapse functionality when using any of [Row Grouping](https://www.ag-grid.com/react-data-grid/grouping/), [Master Detail](https://www.ag-grid.com/react-data-grid/master-detail/) or [Tree Data](https://www.ag-grid.com/react-data-grid/tree-data/).
- [Animate Change Cell Renderers](https://www.ag-grid.com/react-data-grid/change-cell-renderers/#animated-cell-renderers): For animating changes when data is updated.
- [Checkbox Cell Renderer](https://www.ag-grid.com/react-data-grid/cell-data-types/#boolean): For displaying boolean values with a checkbox when `cellDataType` of Boolean is used.

## Custom Components

To render custom content in a grid cell, first define the custom cell component and then configure the column definition to use the component via `cellRenderer` or `cellRendererSelector`, passing custom parameters via `cellRendererParams` as required.

`params.value` passed to a Cell Component may be `null` or `undefined`, e.g. for group rows or rows whose data has not loaded, so custom components must handle this themselves. See [TypeScript Generics](https://www.ag-grid.com/react-data-grid/typescript-generics/) for how typing `ICellRendererParams<TData, TValue>` surfaces this at compile time.

### Creating Custom Components

A cell renderer is a normal React component, whose `props` contain, amongst other things, the value to be rendered. A full description of the props can be found below in the [API Reference](https://www.ag-grid.com/react-data-grid/component-cell-renderer/#api-reference).

```ts
// this comp gets inserted into the Cell
const CustomButtonComp = props => {
    return <>{props.value}</>;
};
```

### Providing Custom Components

The Cell Component for a Column is set via `colDef.cellRenderer` and can be any of the following types:

1. `String`: The name of a registered Cell Component, see [Registering Custom Components](https://www.ag-grid.com/react-data-grid/components/#registering-custom-components)
2. `Component`: Direct reference to a Cell Component.
3. `Inlined Component`: An inlined Cell Component.

| Property | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `cellRenderer` | `any` |  |  | Provide your own cell Renderer component for this column's cells. |

The code snippet below demonstrates each of these method types.

```
const [columnDefs] = useState([
    // 1 - String - The name of a Cell Component registered with the grid.
    {
        field: 'age',
        cellRenderer: 'agGroupCellRenderer',
    },
    // 2 - Component - Provide your own Cell Component directly without registering.
    {
        field: 'sport',
        cellRenderer: MyCustomCellRendererClass,
    },
    // 3 - Inlined Component
    {
        field: 'year',
        cellRenderer: props => {
            // put the value in bold
            return <>Value is <b>{props.value}</b></>;
        }
    }
]);
```

### Providing Custom Components Dynamically

The `colDef.cellRendererSelector` function allows setting different Cell Components for different Rows within a Column.

The `params` passed to `cellRendererSelector` are the same as those passed to the [Cell Renderer Component](https://www.ag-grid.com/react-data-grid/component-cell-renderer/). Typically the selector will use this to check the row's contents and choose a renderer accordingly.

The result is an object with `component` and `params` to use instead of `cellRenderer` and `cellRendererParams`.

| Property | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `cellRendererSelector` | `CellRendererSelectorFunc` |  |  | Callback to select which cell renderer to be used for a given row within the same column. |

This following shows the selector choosing between Mood and Gender Cell Renderers based on the row data.

```js
cellRendererSelector: params => {

    const type = params.data.type;

    if (type === 'gender') {
        return {
            component: GenderCellRenderer,
            params: {values: ['Male', 'Female']}
        };
    }

    if (type === 'mood') {
        return {
            component: MoodCellRenderer
        };
    }

    return undefined;
}
```

Another use case for the Selector function is to only render a custom cell component in leaf nodes when [Row Grouping](https://www.ag-grid.com/react-data-grid/grouping/). This is done by checking `params.node.group` and returning `undefined` for the group nodes.

```js
cellRendererSelector: params => {
    return params.node.group ? undefined : { component: CellRenderer };
},
```

The example below demonstrates the use of `cellRendererSelector` to dynamically select a Cell Component based on the row data.

- The column 'Value' holds data of different types as shown in the column 'Type' (numbers/genders/moods).
- `colDef.cellRendererSelector` is a function that selects the renderer based on the row data.
- The column 'Rendered Value' show the data rendered applying the component and params specified by `colDef.cellRendererSelector`

#### Dynamic Rendering Component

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
  CellEditingStartedEvent,
  CellEditingStoppedEvent,
  ClientSideRowModelModule,
  ColDef,
  ColGroupDef,
  GridApi,
  GridOptions,
  ICellRendererParams,
  ModuleRegistry,
  RowEditingStartedEvent,
  RowEditingStoppedEvent,
  enableDevValidations,
} from "ag-grid-community";
import GenderRenderer from "./genderRenderer.tsx";
import MoodRenderer from "./moodRenderer.tsx";

if (process.env.NODE_ENV !== "production") {
  // Enable extended validations only for development
  enableDevValidations();
}

const modules = [ClientSideRowModelModule];

interface IRow {
  value: number | string;
  type: "age" | "gender" | "mood";
}

const GridExample = () => {
  const containerStyle = useMemo(() => ({ width: "100%", height: "100%" }), []);
  const gridStyle = useMemo(() => ({ height: "100%", width: "100%" }), []);
  const [rowData, setRowData] = useState<IRow[]>([
    { value: 14, type: "age" },
    { value: "Female", type: "gender" },
    { value: "Happy", type: "mood" },
    { value: 21, type: "age" },
    { value: "Male", type: "gender" },
    { value: "Sad", type: "mood" },
  ]);
  const [columnDefs, setColumnDefs] = useState<ColDef[]>([
    { field: "value" },
    {
      headerName: "Rendered Value",
      field: "value",
      cellRendererSelector: (params: ICellRendererParams<IRow>) => {
        const moodDetails = {
          component: MoodRenderer,
        };
        const genderDetails = {
          component: GenderRenderer,
          params: { values: ["Male", "Female"] },
        };
        if (params.data) {
          if (params.data.type === "gender") return genderDetails;
          else if (params.data.type === "mood") return moodDetails;
        }
        return undefined;
      },
    },
    { field: "type" },
  ]);
  const defaultColDef = useMemo<ColDef>(() => {
    return {
      flex: 1,
      cellDataType: false,
    };
  }, []);

  return (
    <AgGridProvider modules={modules}>
      <div style={containerStyle}>
        <div style={gridStyle}>
          <AgGridReact<IRow>
            rowData={rowData}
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

Uses: `ag-grid-react`, `ag-grid-community` · `AgGridReact` · `ClientSideRowModelModule`

[Live example: Dynamic Rendering Component](https://www.ag-grid.com/examples/component-cell-renderer/dynamic-rendering-component/reactFunctionalTs/)

### Custom Props

The `props` passed to the Cell Component can be complemented with custom props. This allows configuring reusable Cell Components - e.g. a component could have buttons that are optionally displayed via additional props.

Complement props to a cell renderer using the Column Definition attribute `cellRendererParams`. When provided, these props will be merged with the grid provided props.

| Property | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `cellRendererParams` | `any` |  |  | Params to be passed to the `cellRenderer` component. |

```js
// define Cell Component to be reused
const ColourCellComp = props => <span style={{color: props.color}}>{props.value}</span>;

const GridExample = () => {
  const [columnDefs] = useState([
       {
           headerName: "Colour 1",
           field: "value",
           cellRenderer: ColourCellComp,
           cellRendererParams: {
              color: 'guinnessBlack'
           }
       },
       {
           headerName: "Colour 2",
           field: "value",
           cellRenderer: ColourCellComp,
           cellRendererParams: {
              color: 'irishGreen'
           }
       }
  ]);

  //...
};
```

This example shows rendering an image with and without custom props and using custom props to pass a callback to a button. The `Refresh Data` button triggers the cell components to refresh by randomising the success data. The `Launch` button logs a message to the developer console.

#### Custom Props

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
  ClientSideRowModelApiModule,
  ClientSideRowModelModule,
  ColDef,
  ColGroupDef,
  GridApi,
  GridOptions,
  ModuleRegistry,
  RowApiModule,
  enableDevValidations,
} from "ag-grid-community";
import "./styles.css";
import CustomButtonComponent from "./customButtonComponent.tsx";
import MissionResultRenderer from "./missionResultRenderer.tsx";
import { useFetchJson } from "./useFetchJson";

if (process.env.NODE_ENV !== "production") {
  // Enable extended validations only for development
  enableDevValidations();
}

const modules = [
  RowApiModule,
  ClientSideRowModelModule,
  ClientSideRowModelApiModule,
];

interface IRow {
  company: string;
  location: string;
  price: number;
  successful: boolean;
}

// Override the icons via cellRendererParams
function successIconSrc(params: boolean) {
  if (params === true) {
    return "https://www.ag-grid.com/example-assets/svg-icons/tick.svg";
  } else {
    return "https://www.ag-grid.com/example-assets/svg-icons/cross.svg";
  }
}

const onClick = () => console.log("Mission Launched");

const GridExample = () => {
  const gridRef = useRef<AgGridReact<IRow>>(null);
  const containerStyle = useMemo(() => ({ width: "100%", height: "100%" }), []);
  const gridStyle = useMemo(() => ({ height: "100%", width: "100%" }), []);

  const [columnDefs, setColumnDefs] = useState<ColDef[]>([
    {
      field: "company",
    },
    {
      field: "successful",
      headerName: "Success",
      cellRenderer: MissionResultRenderer,
    },
    {
      field: "successful",
      headerName: "Success (Custom Props)",
      cellRenderer: MissionResultRenderer,
      cellRendererParams: {
        src: successIconSrc,
      },
    },
    {
      colId: "actions",
      headerName: "Actions",
      cellRenderer: CustomButtonComponent,
      cellRendererParams: (params: any) => ({
        onClick: onClick,
        params,
      }),
      sortable: false,
    },
  ]);
  const defaultColDef = useMemo<ColDef>(() => {
    return {
      flex: 1,
    };
  }, []);

  const { data, loading } = useFetchJson<IRow>(
    "https://www.ag-grid.com/example-assets/small-space-mission-data.json",
  );

  const refreshData = useCallback(() => {
    gridRef.current!.api.forEachNode((rowNode) => {
      rowNode.setDataValue("successful", window.agRandom() > 0.5);
    });
    gridRef.current!.api.refreshClientSideRowModel("sort");
  }, []);

  return (
    <AgGridProvider modules={modules}>
      <div style={containerStyle}>
        <div className="example-wrapper">
          <div className="example-controls">
            <div className="controls-row">
              <button onClick={refreshData}>Refresh Data</button>
            </div>
          </div>

          <div style={gridStyle}>
            <AgGridReact<IRow>
              ref={gridRef}

              rowData={data}
              loading={loading}
              columnDefs={columnDefs}
              defaultColDef={defaultColDef}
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

Uses: `ag-grid-react`, `ag-grid-community` · `AgGridReact` · `RowApiModule`, `ClientSideRowModelModule`, `ClientSideRowModelApiModule`

[Live example: Custom Props](https://www.ag-grid.com/examples/component-cell-renderer/custom-props/reactFunctionalTs/)

### Tooltips

Custom Cell Renderers can register a tooltip by calling the `setTooltip` method on the params passed to the component. See [Tooltips for Custom Components](https://www.ag-grid.com/react-data-grid/tooltips-columns/#tooltips-for-custom-components) for how this interacts with column tooltip options.

Properties available on the `CustomCellRendererProps&lt;TData = any, TValue = any, TContext = any&gt;` interface.

| Property | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `setTooltip` | `Function` |  |  | Sets a tooltip to the main element of this component. `value` The value to be displayed by the tooltip `shouldDisplayTooltip` A function returning a boolean that allows the tooltip to be displayed conditionally. |

The example below registers a tooltip on every Athlete cell, with a `shouldDisplayTooltip` callback that only allows it when the row's Gold value is greater than 1. The following can be noted:

- Hovering Michael Phelps (8 gold medals) shows the tooltip.
- Hovering Natalie Coughlin (1 gold medal) shows no tooltip.
- Edit Natalie Coughlin's Gold value to 2 and hover her Athlete cell again: the tooltip now shows. The callback is evaluated each time the tooltip is about to show, so the cell does not need to be re-rendered.

#### Cell Renderer Tooltips

```tsx
'use client';
import { useFetchJson } from './useFetchJson';
import React, {
  StrictMode,
  useCallback,
  useMemo,
  useRef,
  useState,
} from "react";
import { createRoot } from "react-dom/client";

import type { ColDef } from "ag-grid-community";
import {
  ClientSideRowModelModule,
  NumberEditorModule,
  TextEditorModule,
  TextFilterModule,
  TooltipModule,
  enableDevValidations,
} from "ag-grid-community";
import { AgGridProvider, AgGridReact } from "ag-grid-react";

import AthleteCellRenderer from "./athleteCellRenderer";
import type { IOlympicData } from "./interfaces";
import "./styles.css";

if (process.env.NODE_ENV !== "production") {
  // Enable extended validations only for development
  enableDevValidations();
}

const modules = [
  NumberEditorModule,
  TextEditorModule,
  TextFilterModule,
  ClientSideRowModelModule,
  TooltipModule,
];

const GridExample = () => {
  const gridRef = useRef<AgGridReact<IOlympicData>>(null);
  const containerStyle = useMemo(() => ({ width: "100%", height: "100%" }), []);
  const gridStyle = useMemo(() => ({ height: "100%", width: "100%" }), []);
  const [columnDefs, setColumnDefs] = useState<ColDef[]>([
    { field: "athlete", width: 120, cellRenderer: AthleteCellRenderer },
    { field: "gold", width: 100 },
    { field: "country", width: 150 },
  ]);
  const defaultColDef = useMemo<ColDef>(() => {
    return {
      editable: true,
      minWidth: 100,
      filter: true,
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
            ref={gridRef}
            rowData={data}
            loading={loading}
            columnDefs={columnDefs}
            defaultColDef={defaultColDef}
            tooltipShowDelay={500}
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

Uses: `ag-grid-community`, `ag-grid-react` · `AgGridReact` · `NumberEditorModule`, `TextEditorModule`, `TextFilterModule`, `ClientSideRowModelModule`, `TooltipModule`

[Live example: Cell Renderer Tooltips](https://www.ag-grid.com/examples/component-cell-renderer/dynamic-tooltips/reactFunctionalTs/)

### Defer Slow Cell Components

If a Custom Cell Component is slow to render, the grid may appear unresponsive due to the custom component blocking the main thread. This can be avoided by deferring the rending of slow components as follows:

```js
{
    cellRenderer: 'SlowCellRenderer',
    cellRendererParams: {
        deferRender: true
    }
}
```

Deferred components will be rendered after other cells and only after the grid has stopped scrolling. In the meantime, the loading cell renderer will be displayed. If [Row Grouping](https://www.ag-grid.com/react-data-grid/grouping/) is active only custom cells in leaf nodes will be deferred.

The example below demonstrates the use of `deferRender` to defer the rendering of an artificially slow cell component. The following can be noted when scrolling:

- The column 'Slow Renderer' is deferred and shows the default skeleton cell loader.
- The column 'Slow Renderer Custom' is deferred but uses a custom loading cell defined via `colDef.loadingCellRenderer`.
- The column 'Fast Renderer' is a custom component but not deferred so renders immediately along with the other plain cells.
- The `cellRendererSelector` only returns the Slow Cell Renderer for leaf nodes as an optimisation.

#### Slow Cell Renderer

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
  ICellRendererParams,
  ModuleRegistry,
  enableDevValidations,
} from "ag-grid-community";
import { RowGroupingModule } from "ag-grid-enterprise";
import CustomLoadingCellRenderer from "./customLoadingCellRenderer.tsx";
import FastRenderer from "./fastRenderer.tsx";
import SlowRenderer from "./slowRenderer.tsx";
import { useFetchJson } from "./useFetchJson";
import type { IOlympicData } from './interfaces';

if (process.env.NODE_ENV !== "production") {
  // Enable extended validations only for development
  enableDevValidations();
}

const modules = [ClientSideRowModelModule, RowGroupingModule];

const GridExample = () => {
  const containerStyle = useMemo(() => ({ width: "100%", height: "100%" }), []);
  const gridStyle = useMemo(() => ({ height: "100%", width: "100%" }), []);

  const [columnDefs, setColumnDefs] = useState<ColDef[]>([
    {
      field: "athlete",
      rowGroup: true,
      hide: true,
    },
    {
      field: "country",
      headerName: "Slow Renderer",
      cellRendererSelector: (params: ICellRendererParams) => {
        // Optimisation to only use the slow renderer for leaf nodes and not for groups
        return params.node.group ? undefined : { component: SlowRenderer };
      },
      cellRendererParams: {
        deferRender: true,
      },
    },
    {
      field: "bronze",
      headerName: "Slow Renderer Custom",
      cellRendererSelector: (params: ICellRendererParams) => {
        // Optimisation to only use the slow renderer for leaf nodes and not for groups
        return params.node.group ? undefined : { component: SlowRenderer };
      },
      cellRendererParams: {
        deferRender: true,
      },
      loadingCellRenderer: CustomLoadingCellRenderer,
    },
    {
      field: "gold",
      headerName: "Fast Renderer",
      cellRenderer: FastRenderer,
    },
    {
      field: "sport",
    },
  ]);
  const defaultColDef = useMemo<ColDef>(() => {
    return {
      flex: 1,
      autoHeaderHeight: true,
      wrapHeaderText: true,
    };
  }, []);

  const { data, loading } = useFetchJson<IOlympicData>(
    "https://www.ag-grid.com/example-assets/olympic-winners.json",
  );

  return (
    <AgGridProvider modules={modules}>
      <div style={containerStyle}>
        <div className="example-wrapper">
          <div style={gridStyle}>
            <AgGridReact<IOlympicData>
              rowData={data}
              loading={loading}
              rowBuffer={5}
              groupDefaultExpanded={1}
              columnDefs={columnDefs}
              defaultColDef={defaultColDef}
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

Uses: `ag-grid-react`, `ag-grid-community`, `ag-grid-enterprise` · `AgGridReact` · `ClientSideRowModelModule`, `RowGroupingModule`

[Live example: Slow Cell Renderer](https://www.ag-grid.com/examples/component-cell-renderer/slow-cell-renderer/reactFunctionalTs/)

> **Note**
>
> `deferRender` uses `startTransition` to reduce the priority of deferred components. There is a known limitation in React that transitions are currently batched together meaning all deferred components appear at the same time. For more information, see the React documentation [StartTransition - Caveats](https://react.dev/reference/react/useTransition#starttransition-caveats).

### Lazy Loading Cell Components

The grid supports lazy loading of Custom Cell Components by displaying the `loadingCellRenderer` until the custom cell has loaded.

The example below uses [React.lazy](https://react.dev/reference/react/lazy) to load the cell component for the Lazy Loaded Renderer column with an artificial delay of 3 seconds.

#### Lazy Cell Renderer

```tsx
import { useFetchJson } from './useFetchJson';
"use client";

import React, { StrictMode, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";

import {
  ClientSideRowModelModule,
  enableDevValidations,
} from "ag-grid-community";
import type { ColDef } from "ag-grid-community";
import { AgGridProvider, AgGridReact } from "ag-grid-react";

import { LazyCellLoader } from "./lazyCellComp";
import type { IOlympicData } from './interfaces';

if (process.env.NODE_ENV !== "production") {
  // Enable extended validations only for development
  enableDevValidations();
}

const modules = [ClientSideRowModelModule];

const LazyCellRenderer = React.lazy(LazyCellLoader);

const GridExample = () => {
  const containerStyle = useMemo(() => ({ width: "100%", height: "100%" }), []);
  const gridStyle = useMemo(() => ({ height: "100%", width: "100%" }), []);

  const [columnDefs, setColumnDefs] = useState<ColDef[]>([
    {
      field: "athlete",
    },
    {
      field: "country",
      headerName: "Lazy Loaded Renderer",
      cellRenderer: LazyCellRenderer,
    },
    {
      field: "gold",
    },
    {
      field: "sport",
    },
  ]);
  const defaultColDef = useMemo<ColDef>(() => {
    return {
      flex: 1,
      autoHeaderHeight: true,
      wrapHeaderText: true,
    };
  }, []);

  const { data, loading } = useFetchJson<IOlympicData>(
    "https://www.ag-grid.com/example-assets/olympic-winners.json",
  );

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

Uses: `ag-grid-community`, `ag-grid-react` · `AgGridReact` · `ClientSideRowModelModule`

[Live example: Lazy Cell Renderer](https://www.ag-grid.com/examples/component-cell-renderer/lazy-renderer/reactFunctionalTs/)

### Accessing Instances

After the grid has created an instance of a Cell Component for a cell it is possible to access that instance. This is useful if you want to call a method that you provide on the Cell Component that has nothing to do with the operation of the grid. Accessing Cell Components is done using the grid API `getCellRendererInstances(params)`.

| Property | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `getCellRendererInstances` | `Function` |  |  | Returns the list of active cell renderer instances. [Module](https://www.ag-grid.com/react-data-grid/modules/): `RenderApiModule`. |

An example of getting the Cell Component for exactly one cell is as follows:

```js
// example - get cell renderer for first row and column 'gold'
const firstRowNode = api.getDisplayedRowAtIndex(0);
const params = { columns: ['gold'], rowNodes: [firstRowNode] };
const instances = api.getCellRendererInstances(params);

if (instances.length > 0) {
    // got it, user must be scrolled so that it exists
    const instance = instances[0];
}
```

Note that this method will only return instances of the Cell Component that exists. Due to Row and Column Virtualisation, Cell Components will only exist for Cells that are within the viewport of the Vertical and Horizontal scrolls.

The example below demonstrates custom methods on Cell Components called by the application. The following can be noted:

- The medal columns are all using the user defined `MedalCellRenderer`. The Cell Component has an arbitrary method `medalUserFunction()` which prints some data to the developer console.
- The **Gold** button executes a method on all instances of the Cell Component in the gold column and prints the data to the developer console.
- The **First Row Gold** button executes a method on the gold cell of the first row only and prints data to the developer console. Note that the `getCellRendererInstances()` method will return nothing if the grid is scrolled far past the first row showing row virtualisation in action.
- The **All Cells** button executes a method on all instances of all Cell Components and prints data to the developer console.

#### Get Cell Renderer

```tsx
'use client';
import { useFetchJson } from './useFetchJson';
import React, {
  StrictMode,
  useCallback,
  useMemo,
  useRef,
  useState,
} from "react";
import { createRoot } from "react-dom/client";

import type { ColDef, ValueGetterParams } from "ag-grid-community";
import {
  ClientSideRowModelModule,
  NumberEditorModule,
  NumberFilterModule,
  RenderApiModule,
  RowApiModule,
  TextEditorModule,
  TextFilterModule,
  enableDevValidations,
} from "ag-grid-community";
import { AgGridProvider, AgGridReact } from "ag-grid-react";

import type { IOlympicData } from "./interfaces";
import MedalCellRenderer from "./medalCellRenderer";

if (process.env.NODE_ENV !== "production") {
  // Enable extended validations only for development
  enableDevValidations();
}

const modules = [
  RenderApiModule,
  NumberEditorModule,
  TextEditorModule,
  TextFilterModule,
  NumberFilterModule,
  RowApiModule,
  ClientSideRowModelModule,
];

const GridExample = () => {
  const gridRef = useRef<AgGridReact<IOlympicData>>(null);
  const containerStyle = useMemo(() => ({ width: "100%", height: "100%" }), []);
  const gridStyle = useMemo(() => ({ height: "100%", width: "100%" }), []);

  const [columnDefs, setColumnDefs] = useState<ColDef[]>([
    { field: "athlete", width: 150 },
    { field: "country", width: 150 },
    { field: "year", width: 100 },
    { field: "gold", width: 100, cellRenderer: MedalCellRenderer },
    { field: "silver", width: 100, cellRenderer: MedalCellRenderer },
    { field: "bronze", width: 100, cellRenderer: MedalCellRenderer },
    {
      field: "total",
      editable: false,
      valueGetter: (params: ValueGetterParams) =>
        params.data.gold + params.data.silver + params.data.bronze,
      width: 100,
    },
  ]);
  const defaultColDef = useMemo<ColDef>(() => {
    return {
      editable: true,
      flex: 1,
      minWidth: 100,
      filter: true,
    };
  }, []);

  const { data, loading } = useFetchJson<IOlympicData>(
    "https://www.ag-grid.com/example-assets/olympic-winners.json",
  );

  const onCallGold = useCallback(() => {
    console.log("=========> calling all gold");
    // pass in list of columns, here it's gold only
    const params = { columns: ["gold"] };
    const instances = gridRef.current!.api.getCellRendererInstances(
      params,
    ) as any[];
    instances.forEach((instance) => {
      instance.medalUserFunction();
    });
  }, []);

  const onFirstRowGold = useCallback(() => {
    console.log("=========> calling gold row one");
    // pass in one column and one row to identify one cell
    const firstRowNode = gridRef.current!.api.getDisplayedRowAtIndex(0)!;
    const params = { columns: ["gold"], rowNodes: [firstRowNode] };
    const instances = gridRef.current!.api.getCellRendererInstances(
      params,
    ) as any[];
    instances.forEach((instance) => {
      instance.medalUserFunction();
    });
  }, []);

  const onCallAllCells = useCallback(() => {
    console.log("=========> calling everything");
    // no params, goes through all rows and columns where cell renderer exists
    const instances = gridRef.current!.api.getCellRendererInstances() as any[];
    instances.forEach((instance) => {
      instance.medalUserFunction();
    });
  }, []);

  return (
    <AgGridProvider modules={modules}>
      <div style={containerStyle}>
        <div className="example-wrapper">
          <div className="example-controls">
            <div className="controls-row">
              <button onClick={onCallGold}>Gold</button>
              <button onClick={onFirstRowGold}>First Row Gold</button>
              <button onClick={onCallAllCells}>All Cells</button>
            </div>
          </div>

          <div style={gridStyle}>
            <AgGridReact<IOlympicData>
              ref={gridRef}
              rowData={data}
              loading={loading}
              columnDefs={columnDefs}
              defaultColDef={defaultColDef}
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

Uses: `ag-grid-community`, `ag-grid-react` · `AgGridReact` · `RenderApiModule`, `NumberEditorModule`, `TextEditorModule`, `TextFilterModule`, `NumberFilterModule`, `RowApiModule`, `ClientSideRowModelModule`

[Live example: Get Cell Renderer](https://www.ag-grid.com/examples/component-cell-renderer/get-cell-renderer/reactFunctionalTs/)

### Keyboard Navigation

When using custom Cell Components, the custom Cell Component is responsible for implementing support for keyboard navigation among its focusable elements. This is why by default, focusing a grid cell with a custom Cell Component will focus the entire cell instead of any of the elements inside the custom cell renderer.

In order to handle focus in your custom cell component, implement [Custom Cell Component Keyboard Navigation](https://www.ag-grid.com/react-data-grid/keyboard-navigation/#custom-cell-component).

### Handling Mouse Events

By default when a cell is clicked on, the grid will perform actions including:

- Focusing the cell.
- Updating the cell selection, if [Cell Selection](https://www.ag-grid.com/react-data-grid/cell-selection/) is enabled.
- Selecting the row, if [Row Selection](https://www.ag-grid.com/react-data-grid/row-selection/) is enabled.
- Starting editing, if [Editing](https://www.ag-grid.com/react-data-grid/cell-editing/) is enabled.

This behaviour may not be desirable for custom cell components, e.g. if they contain interactive elements. In this situation, the grid can be prevented from handling the mouse event (`'click'`, `'dblclick'`, `'mousedown'` or `'touchstart'`), by passing the `suppressMouseEventHandling` callback to `cellRendererParams`.

```jsx
const [columnDefs, setColumnDefs] = useState([
    {
        colId: 'customButton',
        cellRenderer: CustomButtonComponent,
        cellRendererParams: {
            suppressMouseEventHandling: (params) => true,
        },
    },
]);

<AgGridReact
    columnDefs={columnDefs}
    /* other props ... */
/>
```

| Property | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `suppressMouseEventHandling` | `Function` |  |  | Return `true` to prevent the grid from handling the following mouse events: `'click'`, `'dblclick'`, `'mousedown'`, `'touchstart'`. This will prevent actions performed via the mouse, such as focusing a cell, selecting a row, starting a cell selection, or starting an edit. This will not prevent the grid from firing events for these mouse events (e.g. `onCellClicked`), but the events will have the `isEventHandlingSuppressed` property set to match the return value. |

Note that whilst the callback will prevent the grid from performing actions, it will still continue to fire events (e.g. `onCellClicked`). These events will have the `isEventHandlingSuppressed` property set to `true` if the callback returns `true`.

The following example demonstrates using `suppressMouseEventHandling` with cell selection, row selection, and editing. Mouse events are suppressed for the Button column.

#### Handling Mouse Events

```tsx
"use client";

import React, { StrictMode, useCallback, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";

import type {
  CellClickedEvent,
  CellDoubleClickedEvent,
  CellMouseDownEvent,
  ColDef,
  EventCellRendererParams,
  RowClickedEvent,
  RowDoubleClickedEvent,
  RowSelectionOptions,
  SuppressMouseEventHandlingParams,
} from "ag-grid-community";
import {
  ClientSideRowModelModule,
  NumberEditorModule,
  RowSelectionModule,
  TextEditorModule,
} from "ag-grid-community";
import { CellSelectionModule } from "ag-grid-enterprise";
import { AgGridProvider, AgGridReact } from "ag-grid-react";

import CustomButtonComponent from "./customButtonComponent";

const modules = [
  ClientSideRowModelModule,
  CellSelectionModule,
  RowSelectionModule,
  TextEditorModule,
  NumberEditorModule,
];

const GridExample = () => {
  const containerStyle = useMemo(() => ({ width: "100%", height: "100%" }), []);
  const gridStyle = useMemo(() => ({ height: "100%", width: "100%" }), []);
  const [rowData, setRowData] = useState<any[]>([
    { id: 1 },
    { id: 2 },
    { id: 3 },
    { id: 4 },
  ]);
  const defaultColDef = useMemo(
    () => ({
      editable: true,
    }),
    [],
  );
  const [columnDefs, setColumnDefs] = useState<ColDef[]>([
    {
      field: "id",
    },
    {
      colId: "customButton",
      headerName: "Button",
      cellRenderer: CustomButtonComponent,
      cellRendererParams: {
        suppressMouseEventHandling: (
          params: SuppressMouseEventHandlingParams,
        ) => {
          console.log("suppressMouseEventHandling", params);
          return true;
        },
      } as EventCellRendererParams,
    },
  ]);

  const [cellSelection, setCellSelection] = useState<boolean>();
  const [rowSelection, setRowSelection] = useState<RowSelectionOptions>();

  const toggleCellSelection = useCallback(() => {
    setCellSelection((prev) => !prev);
  }, []);

  const toggleRowSelection = useCallback(() => {
    setRowSelection((prev) =>
      prev
        ? undefined
        : {
            mode: "multiRow",
            enableClickSelection: true,
          },
    );
  }, []);
  const onMouseEvent = useCallback(
    (
      e:
        | CellClickedEvent
        | CellDoubleClickedEvent
        | CellMouseDownEvent
        | RowClickedEvent
        | RowDoubleClickedEvent,
    ) => {
      console.log(
        e.type,
        "isEventHandlingSuppressed",
        e.isEventHandlingSuppressed,
      );
    },
    [],
  );

  return (
    <AgGridProvider modules={modules}>
      <div style={containerStyle}>
        <div className="example-wrapper">
          <div className="example-controls">
            <div className="controls-row">
              <button onClick={toggleCellSelection}>
                {cellSelection ? "Disable" : "Enable"} Cell Selection
              </button>
              <button onClick={toggleRowSelection}>
                {rowSelection ? "Disable" : "Enable"} Row Selection
              </button>
            </div>
          </div>

          <div style={gridStyle}>
            <AgGridReact
              rowData={rowData}
              defaultColDef={defaultColDef}
              columnDefs={columnDefs}
              cellSelection={cellSelection}
              rowSelection={rowSelection}
              onCellClicked={onMouseEvent}
              onCellMouseDown={onMouseEvent}
              onCellDoubleClicked={onMouseEvent}
              onRowClicked={onMouseEvent}
              onRowDoubleClicked={onMouseEvent}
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

Uses: `ag-grid-community`, `ag-grid-enterprise`, `ag-grid-react` · `AgGridReact` · `ClientSideRowModelModule`, `CellSelectionModule`, `RowSelectionModule`, `TextEditorModule`, `NumberEditorModule`

[Live example: Handling Mouse Events](https://www.ag-grid.com/examples/component-cell-renderer/handling-mouse-events/reactFunctionalTs/)

It is also possible to stop propagation on mouse events from within a custom cell component, but this must be done for each of the mouse events described above.

To manually prevent the grid from handling mouse events, the "capture" versions of event handlers must be used, e.g. `onClickCapture` instead of `onClick`.

### API Reference

Properties available on the `CustomCellRendererProps&lt;TData = any, TValue = any, TContext = any&gt;` interface.

| Property | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `value` | [`TValue \| null \| undefined`](https://www.ag-grid.com/react-data-grid/typescript-generics/#cell-value-tvalue) |  |  | Value to be rendered. May be `null` or `undefined`, so the renderer must handle this. Common causes: Group rows Rows whose data has not loaded The `field` is absent from the row data |
| `valueFormatted` | `string \| null \| undefined` |  |  | Formatted value to be rendered. |
| `fullWidth` | `boolean` |  |  | True if this is a full width row. |
| `pinned` | `'left' \| 'right' \| null` |  |  | Pinned state of the cell. |
| `data` | [`TData \| undefined`](https://www.ag-grid.com/react-data-grid/typescript-generics/#row-data-tdata) |  |  | The row's data. Data property can be `undefined` when row grouping or loading infinite row models. |
| `node` | [`IRowNode`](https://www.ag-grid.com/react-data-grid/row-object/) |  |  | The row node. |
| `colDef` | [`ColDef`](https://www.ag-grid.com/react-data-grid/column-properties/) |  |  | The cell's column definition. |
| `column` | [`Column`](https://www.ag-grid.com/react-data-grid/column-object/) |  |  | The cell's column. |
| `eGridCell` | [`HTMLElement`](https://developer.mozilla.org/en-US/docs/Web/API/HTMLElement) |  |  | The grid's cell, a DOM div element. |
| `eParentOfValue` | [`HTMLElement`](https://developer.mozilla.org/en-US/docs/Web/API/HTMLElement) |  |  | The parent DOM item for the cell renderer, same as eGridCell unless using checkbox selection. |
| `getValue` | `Function` |  |  | Convenience function to get most recent up to data value. |
| `setValue` | `Function` |  |  | Convenience function to set the value. The `value` argument may be `null` or `undefined`; callers should handle this. |
| `formatValue` | `Function` |  |  | Convenience function to format a value using the column's formatter. The `value` argument may be `null` or `undefined`; callers should handle this. |
| `refreshCell` | `Function` |  |  | Convenience function to refresh the cell. |
| `registerRowDragger` | `Function` |  |  | registerRowDragger: `rowDraggerElement` The HTMLElement to be used as Row Dragger `dragStartPixels` The amount of pixels required to start the drag (Default: 4) `value` The value to be displayed while dragging. Note: Only relevant with Full Width Rows. `suppressVisibilityChange` Set to `true` to prevent the Grid from hiding the Row Dragger when it is disabled. |
| `setTooltip` | `Function` |  |  | Sets a tooltip to the main element of this component. `value` The value to be displayed by the tooltip `shouldDisplayTooltip` A function returning a boolean that allows the tooltip to be displayed conditionally. |
| `api` | [`GridApi`](https://www.ag-grid.com/react-data-grid/grid-api/) |  |  | The grid api. |
| `context` | [`TContext`](https://www.ag-grid.com/react-data-grid/typescript-generics/#context-tcontext) |  |  | Application context as set on `gridOptions.context`. |
