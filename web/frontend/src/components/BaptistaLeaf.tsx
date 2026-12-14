// src/components/BaptistaLeaf.tsx
export function BaptistaLeaf({ size = 26, color = '#D95338' }: { size?: number; color?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 36 36"
      width={size}
      height={size}
      fill="none"
      aria-hidden="true"
      className="shrink-0"
    >
      <path
        d="M29.5 6.5C29.5 6.5 29.8 19.2 23.4 25.6C17.8 31.2 9.4 30.6 6.8 28.0C4.2 25.4 3.6 17.0 9.2 11.4C15.6 5.0 29.5 6.5 29.5 6.5Z"
        stroke={color}
        strokeWidth="2.2"
        strokeLinejoin="round"
      />
      <path d="M7.5 28.5L26.5 9.5" stroke={color} strokeWidth="2.1" strokeLinecap="round" />
      <path d="M13.5 22.5L13.0 16.5" stroke={color} strokeWidth="1.8" strokeLinecap="round" />
      <path d="M17.5 18.5L17.0 12.5" stroke={color} strokeWidth="1.8" strokeLinecap="round" />
      <path d="M21.5 14.5L21.0 10.0" stroke={color} strokeWidth="1.8" strokeLinecap="round" />
      <path d="M13.5 22.5L19.5 23.0" stroke={color} strokeWidth="1.8" strokeLinecap="round" />
      <path d="M17.5 18.5L23.5 19.0" stroke={color} strokeWidth="1.8" strokeLinecap="round" />
      <path d="M21.5 14.5L26.0 15.0" stroke={color} strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}
