const P: Record<string, string> = {
  home: 'M4 11l8-7 8 7v9H4z M10 20v-6h4v6',
  user: 'M12 12a4 4 0 100-8 4 4 0 000 8z M4 21c0-4 4-6 8-6s8 2 8 6',
  pulse: 'M3 12h4l3-7 4 14 3-7h4',
  book: 'M5 4h14v16H5z M9 4v16',
  check: 'M6 3h12v18l-6-3-6 3z M9 10l2 2 4-4',
  doc: 'M6 3h9l4 4v14H6z M9 12h7 M9 16h7',
  bell: 'M6 17V11a6 6 0 0112 0v6l2 2H4z M10 21h4',
  gear: 'M12 15a3 3 0 100-6 3 3 0 000 6z M12 2v4 M12 18v4 M2 12h4 M18 12h4 M5 5l3 3 M16 16l3 3 M5 19l3-3 M16 8l3-3',
  moon: 'M20 14A8 8 0 1110 4a7 7 0 0010 10z',
  search: 'M11 18a7 7 0 100-14 7 7 0 000 14z M16 16l5 5',
  star: 'M12 3l2 6 6 2-6 2-2 6-2-6-6-2 6-2z',
  loop: 'M4 12a8 8 0 0114-5l2 2 M20 4v5h-5 M20 12a8 8 0 01-14 5l-2-2 M4 20v-5h5',
  leaf: 'M5 19C5 9 11 4 20 4c0 9-5 15-15 15z M5 19l8-8',
  plus: 'M12 5v14 M5 12h14',
  close: 'M6 6l12 12 M18 6L6 18',
  hand: 'M9 11V5a2 2 0 014 0v6 M13 10a2 2 0 014 0v4a6 6 0 01-6 6c-4 0-6-4-7-7l3-1 2 2',
  cal: 'M4 6h16v14H4z M4 10h16 M9 3v4 M15 3v4',
}

export default function Icon({ n, s = 18 }: { n: string; s?: number }) {
  return (
    <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={P[n]} />
    </svg>
  )
}
