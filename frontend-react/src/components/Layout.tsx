import { ReactNode } from 'react';
import Navbar from './Navbar';
import Footer from './Footer';
import EmailVerification from './EmailVerification';
import { HalloweenBanner } from './Halloween';
import { ChristmasBanner } from './Christmas';
import { useLocation } from 'react-router';
import { frameClasses } from '../lib/frame';
import BuddyMount from './buddy/BuddyMount';

export default function Layout({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  // The chat is one viewport tall; main is never a stacking context (lib/frame.ts).
  const frame = frameClasses(pathname);
  return (
    <div className={frame.frame}>
      <Navbar />
      <HalloweenBanner />
      <ChristmasBanner />
      <main className={frame.main}>
        <EmailVerification key={pathname} />
        {children}
      </main>
      {frame.footer && <Footer />}
      {/* Forge, the helper in the corner: loaded on its own once the page is idle. */}
      <BuddyMount />
    </div>
  );
}
