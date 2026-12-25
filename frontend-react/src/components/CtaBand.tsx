import type { ReactNode } from 'react';

/** The orange block that ends a page: one title, what you get, one button. */
export default function CtaBand({ title, body, children }: { title: string; body: ReactNode; children: ReactNode }) {
  return (
    <section className="band-hot pixel-edge">
      <div className="page py-14 sm:py-20">
        <h2 className="h-display">{title}</h2>
        <div className="mt-6 grid items-end gap-8 sm:mt-8 lg:grid-cols-[minmax(0,1fr)_auto]">
          <p className="lead max-w-3xl">{body}</p>
          {children}
        </div>
      </div>
    </section>
  );
}
