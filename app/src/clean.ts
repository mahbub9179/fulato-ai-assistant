import DOMPurify from 'dompurify'

/** HTML from a model, a file or a saved document, made safe before it goes into the page: no scripts, no event handlers,
 *  no forms, and no pictures from other sites (their address could carry the text away). */
const purify = DOMPurify(window)
purify.addHook('uponSanitizeAttribute', (node, a) => {
  if ((a.attrName === 'src' || a.attrName === 'srcset') && !/^(data:image\/(png|jpe?g|gif|webp);|blob:)/i.test(a.attrValue)) a.keepAttr = false
  if (a.attrName === 'style' && /url\s*\(|expression|@import/i.test(a.attrValue)) a.keepAttr = false
  void node
})
export const safeDoc = (html: string) => purify.sanitize(String(html || ''), {
  USE_PROFILES: { html: true }, FORBID_TAGS: ['style', 'form', 'input', 'button', 'textarea', 'select', 'video', 'audio', 'source', 'picture'],
  FORBID_ATTR: ['background', 'poster', 'ping'],
})
