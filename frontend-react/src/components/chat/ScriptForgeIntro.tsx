import { Link } from 'react-router';
import { LANDING_LINK_LABELS, LANDING_PAGES } from '../../lib/landingPages';

/** What ScriptForge is, under a signed-out visitor's empty chat (Generate
 * mode) — the prerendered /scriptforge's only text besides the heading. No
 * prices here: they come from /models/tiers and /credits/packs, and the send
 * button names its own. */
export default function ScriptForgeIntro() {
  return (
    <div className="mt-14 grid gap-x-10 gap-y-8 border-t-2 border-line-strong pt-8 sm:grid-cols-2">
      <section className="sm:col-span-2">
        <h2 className="text-xl font-bold">How ScriptForge works</h2>
        <ol className="mt-3 grid gap-x-10 gap-y-3 text-muted sm:grid-cols-3">
          <li>Pick the framework (QBCore, ESX, Qbox or Standalone) and describe the resource in plain English.</li>
          <li>Turn on Plan to see the files, events and config options it will write and change them first. Plans are free.</li>
          <li>Generate. You get every file of the resource, fxmanifest.lua, client, server, config, NUI and SQL where it needs them, with a README.</li>
        </ol>
      </section>

      <section>
        <h2 className="text-xl font-bold">Checked before you get it</h2>
        <p className="mt-2 text-muted">
          Every build's Lua is compiled, its server code is scanned for exploitable events and client-trusted money, and
          its NUI page is checked against the Lua that drives it. A build that doesn't compile or comes back incomplete is not
          delivered and costs nothing. Ask for changes in the same chat and the resource is updated.
        </p>
      </section>

      <section>
        <h2 className="text-xl font-bold">Already have a script?</h2>
        <p className="mt-2 text-muted">
          Switch the composer to Convert to move a resource between QBCore, ESX and Qbox, or to Fix to send a broken one
          with its console error and get it back with every change shown. You can also attach a screenshot of a UI to
          have it rebuilt.
        </p>
      </section>

      <nav aria-label="Generators" className="flex flex-wrap gap-x-5 gap-y-2 text-sm sm:col-span-2">
        {LANDING_PAGES.map((p) => <Link key={p.path} to={p.path} className="link">{LANDING_LINK_LABELS[p.path]}</Link>)}
        <Link to="/pricing" className="link">Pricing</Link>
      </nav>
    </div>
  );
}
