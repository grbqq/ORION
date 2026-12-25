import { useEffect } from 'react';

/** Set the browser tab title for the current page (announced by screen readers). */
export function useDocumentTitle(title: string | null | undefined): void {
  useEffect(() => {
    const previous = document.title;
    document.title = title ? `${title} · ORION` : 'ORION · Research workspace';
    return () => {
      document.title = previous;
    };
  }, [title]);
}
