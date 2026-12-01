const paths = {
  brand: 'M3 17 11 3l3 8 7 3-14 7 2-5-6 1Z',
  filters: 'M4 6h16M4 12h16M4 18h16M8 4v4m8 2v4m-6 2v4',
  results: 'M5 5h14v14H5zM8 9h8m-8 3h8m-8 3h5',
  resumes: 'M6 3h9l3 3v15H6zM14 3v4h4M9 16h6m-6 2h6m-2-7a1 1 0 1 0-2 0 1 1 0 0 0 2 0Z',
  review: 'm12 3 2.2 6.8L21 12l-6.8 2.2L12 21l-2.2-6.8L3 12l6.8-2.2L12 3Z',
  progress: 'M4 5h16v15H4zM8 3v4m8-4v4M8 12l2 2 5-5M8 17h8',
  library: 'M4 4h16v17H4zM8 4v17m3-12h6m-6 4h6m-6 4h4',
  config: 'M9 3h6l1 3 3 1 2 5-2 5-3 1-1 3H9l-1-3-3-1-2-5 2-5 3-1 1-3Zm6 9a3 3 0 1 0-6 0 3 3 0 0 0 6 0Z',
  search: 'M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13Zm10 15.5-5.2-5.2',
  arrow: 'M5 12h14m-5-5 5 5-5 5',
  refresh: 'M20 11a8 8 0 1 0-2.4 5.7M20 4v7h-7',
  check: 'M4 12.5 9 17.5 20 6.5',
} as const

export type WorkspaceIconName = keyof typeof paths

export default function WorkspaceIcon({ name }: { name: WorkspaceIconName }) {
  return <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]}/></svg>
}
