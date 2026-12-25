import { ArrowLeft, Orbit } from 'lucide-react';
import { Link } from 'react-router-dom';

import { buttonClass } from '@/components/ui/Button';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';

export default function NotFoundPage() {
  useDocumentTitle('Page not found');
  return (
    <main className="flex min-h-screen items-center justify-center bg-canvas px-6 py-16">
      <div className="w-full max-w-md text-center">
        <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl border border-line bg-sidebar text-sidebar-accent">
          <Orbit aria-hidden="true" className="h-5 w-5" />
        </span>
        <p className="eyebrow mt-6">404</p>
        <h1 className="mt-2 font-serif text-3xl font-semibold tracking-tight text-ink">
          This page doesn&rsquo;t exist
        </h1>
        <p className="mt-3 text-sm leading-6 text-muted">
          The link may be outdated, or the research it pointed to may have been removed. Head back
          to the overview to pick up your work.
        </p>
        <Link to="/" className={buttonClass({ variant: 'primary', className: 'mt-6' })}>
          <ArrowLeft aria-hidden="true" className="h-4 w-4" />
          Back to overview
        </Link>
      </div>
    </main>
  );
}
