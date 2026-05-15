---
applyTo: "app/frontend/src/**"
---

# Frontend Conventions

## Data fetching
All API calls go through `src/api/queries.ts` using axios. Add new fetchers there:
```ts
export const fetchMyResource = (id: string) =>
  api.get<MyType>(`/my_resource/${id}`).then((r) => r.data)
```

Consume in components with TanStack Query:
```tsx
const { data, isLoading, isError, refetch } = useQuery({
  queryKey: ['my_resource', id],
  queryFn: () => fetchMyResource(id),
})
```

## Types
All response types live in `src/api/types.ts`. Add an interface there for every new API response shape.

## Component structure
- One component per file under `src/components/`.
- Small helper components (e.g. `StatCard`, `Spinner`) are defined locally in the same file, not exported.
- Use `AlertCircle` + `RefreshCw` from `lucide-react` for error/retry UI — match the pattern in `StatsDashboard.tsx`.

## Styling
Tailwind utility classes only — no inline styles, no separate CSS modules. Accent colour is `indigo-600`.

## Charts
Use Recharts (`ResponsiveContainer` wrapping the chart) for standard bar/area/line charts. Use D3 directly only for custom layouts that Recharts can't express.

## API unavailability
Every data-heavy page should handle the loading/error states explicitly:
```tsx
if (isLoading) return <Spinner />
if (isError) return <ApiUnavailable onRetry={refetch} isRetrying={isLoading} />
```
