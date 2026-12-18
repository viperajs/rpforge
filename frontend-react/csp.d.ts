export declare function scriptHash(code: string): string;
/** Inline scripts the browser would run: no src=, and not data blocks such as
 * JSON-LD (type="application/ld+json"), which CSP doesn't govern. */
export declare function inlineScriptsOf(html: string): string[];
export declare const META_PIXEL_HOSTS: {
    script: string;
    events: string;
};
export declare function buildCsp({ apiOrigin, inlineScripts, metaPixel }: {
    apiOrigin: string;
    inlineScripts: string[];
    metaPixel?: boolean;
}): string;
/** `html` with the policy as the first thing after <meta charset> (or first in
 * <head>), so it governs every script that follows. */
export declare function injectCsp(html: string, apiUrl: string, { metaPixel }?: {
    metaPixel?: boolean;
}): string;
