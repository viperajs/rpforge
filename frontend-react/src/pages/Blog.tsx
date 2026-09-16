import { useEffect } from 'react';
import { Link, useParams } from 'react-router-dom';
import { POSTS, postBySlug, type Block } from '../lib/blog';

// Блоковете покриват само това, което статиите ползват. Ако някога потрябва
// нещо повече, по-добре е да се добави тип тук, отколкото markdown зависимост.
function renderBlock(b: Block, i: number) {
  switch (b.t) {
    case 'h2':
      return <h2 key={i} className="text-2xl sm:text-3xl font-bold mt-12 mb-4 tracking-tight">{b.text}</h2>;
    case 'h3':
      return <h3 key={i} className="text-xl font-semibold mt-8 mb-3">{b.text}</h3>;
    case 'p':
      return <p key={i} className="text-[#a1a1aa] leading-relaxed mb-4">{b.text}</p>;
    case 'code':
      return (
        <pre key={i} className="code-block overflow-x-auto text-sm my-6 p-4 rounded-lg bg-[#0d0f14] border border-[#1f2430]">
          <code>{b.text}</code>
        </pre>
      );
    case 'ul':
      return (
        <ul key={i} className="list-disc pl-6 mb-4 space-y-2 text-[#a1a1aa]">
          {b.items.map((it, j) => <li key={j}>{it}</li>)}
        </ul>
      );
    case 'quote':
      return (
        <blockquote key={i} className="border-l-2 border-emerald-400 pl-5 my-8 text-xl text-white font-medium">
          {b.text}
        </blockquote>
      );
  }
}

export default function Blog() {
  const { slug } = useParams();
  const post = slug ? postBySlug(slug) : undefined;

  useEffect(() => { window.scrollTo(0, 0); }, [slug]);

  // Непознат slug: не показваме празна страница, връщаме към индекса.
  if (slug && !post) {
    return (
      <div className="max-w-3xl mx-auto px-4 py-24 text-center">
        <h1 className="text-3xl font-bold mb-4">Post not found</h1>
        <Link to="/blog" className="text-emerald-400 underline underline-offset-4">Back to all posts</Link>
      </div>
    );
  }

  if (post) {
    return (
      <article className="max-w-3xl mx-auto px-4 py-16 sm:py-24">
        <Link to="/blog" className="text-sm text-[#71717a] hover:text-emerald-400 transition-colors">← All posts</Link>
        <h1 className="text-3xl sm:text-5xl font-black mt-6 mb-4 tracking-tight leading-tight font-display">{post.title}</h1>
        <p className="text-sm text-[#52525b] mb-10">
          <time dateTime={post.date}>{post.date}</time> · {post.readingMinutes} min read
        </p>
        {post.blocks.map(renderBlock)}
        <div className="mt-16 pt-8 border-t border-[#1f2430]">
          <p className="text-[#a1a1aa] mb-4">
            RP Forge writes complete FiveM resources — Lua, NUI and SQL — from a plain-English
            description. Prepaid credits, no subscription.
          </p>
          <Link to="/scriptforge" className="btn-primary inline-flex">Try ScriptForge</Link>
        </div>
      </article>
    );
  }

  return (
    <div className="max-w-3xl mx-auto px-4 py-16 sm:py-24">
      <h1 className="text-4xl sm:text-5xl font-black mb-4 tracking-tight font-display">Blog</h1>
      <p className="text-[#71717a] mb-12">Notes on building for FiveM — what breaks, and why.</p>
      <div className="space-y-8">
        {POSTS.map(p => (
          <Link key={p.slug} to={`/blog/${p.slug}`} className="block card p-6 hover:border-emerald-400/40 transition-colors">
            <h2 className="text-xl sm:text-2xl font-bold mb-2 tracking-tight">{p.title}</h2>
            <p className="text-[#a1a1aa] mb-3 leading-relaxed">{p.description}</p>
            <p className="text-sm text-[#52525b]">
              <time dateTime={p.date}>{p.date}</time> · {p.readingMinutes} min read
            </p>
          </Link>
        ))}
      </div>
    </div>
  );
}
