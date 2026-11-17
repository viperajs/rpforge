/**
 * One take from the voice service's text-to-speech API, with per-character
 * timings. Returns { status, audio, alignment } — status 402 with
 * `paid_plan_required` when the plan cannot use the voice through the API.
 */
import { readKey } from './key.mjs';

export async function speak(text, voice, voice_settings, model_id = 'eleven_multilingual_v2') {
  const res = await fetch(`https://api.elevenlabs.io/v1/text-to-speech/${voice}/with-timestamps?output_format=mp3_44100_128`, {
    method: 'POST',
    headers: { 'xi-api-key': readKey(), 'content-type': 'application/json' },
    body: JSON.stringify({ text, model_id, voice_settings }),
  });
  if (!res.ok) return { status: res.status, error: (await res.text()).slice(0, 400) };
  const body = await res.json();
  return { status: 200, audio: Buffer.from(body.audio_base64, 'base64'), alignment: body.alignment };
}
