import React from "react";

export default function OpdiLogo({ size = 38 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-label="Logo OPDI"
    >
      <rect width="40" height="40" rx="10" fill="#7B1E2B" />
      <circle cx="20" cy="20" r="13" stroke="rgba(255,255,255,0.28)" strokeWidth="1.5" />
      <path
        d="M28.5 13.5L18.6 18.8L12.4 16.9L10.8 18.2L15.7 21.4L13.8 25.5L11.2 25.8L10.3 27L13.7 28.1L14.8 31.5L16 30.6L16.3 28L20.4 26.1L23.6 31L24.9 29.4L23 23.2L28.5 13.5Z"
        fill="#FFFFFF"
      />
    </svg>
  );
}
