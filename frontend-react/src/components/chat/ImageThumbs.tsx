import { useEffect, useState } from 'react';
import Icon from '../Icon';
import { screenshotUrl, type Screenshot } from '../../lib/imageApi';

/** The screenshots sent with a message. The server keeps them for 24 hours;
 * after that only a placeholder is left. */
export default function ImageThumbs({ images }: { images: Screenshot[] }) {
  return (
    <div className="chat-shots chat-shots-sent">
      {images.map((img) => <Thumb key={img.id} img={img} />)}
    </div>
  );
}

function Thumb({ img }: { img: Screenshot }) {
  const [url, setUrl] = useState<string | null>(null);
  const [gone, setGone] = useState(!img.available);

  useEffect(() => {
    if (!img.available) { setGone(true); return; }
    let live = true;
    const shown = screenshotUrl(img.id);
    shown.url.then((u) => { if (live) setUrl(u); }).catch(() => { if (live) setGone(true); });
    return () => { live = false; shown.release(); };
  }, [img.id, img.available]);

  if (gone) {
    return (
      <figure className="chat-shot is-gone" title="Screenshots are deleted 24 hours after they're used">
        <Icon name="image" />
        <figcaption>Deleted</figcaption>
      </figure>
    );
  }
  return (
    <figure className="chat-shot">
      {url ? (
        <a href={url} target="_blank" rel="noopener noreferrer" title="Open the screenshot">
          <img src={url} alt="Screenshot sent with this message" width={img.width} height={img.height} />
        </a>
      ) : <span className="chat-shot-loading" />}
    </figure>
  );
}
