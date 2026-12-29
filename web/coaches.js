/* Faces for the coaches, drawn from a few shapes. */
const skin = "#c98d62", ink = "#14212b";
const eyes = '<circle cx="40" cy="52" r="3.5"/><circle cx="60" cy="52" r="3.5"/>';
const head = extra => `<path d="M22 100q2-24 28-24t28 24z" fill="${extra}"/><rect x="43" y="66" width="14" height="14" fill="${skin}"/><ellipse cx="50" cy="50" rx="21" ry="24" fill="${skin}"/>`;
export const FACES = {
  coach: `${head("#f3b90c")}<path d="M29 44q0-23 21-23t21 23l-3-6H32z" fill="${ink}"/>${eyes}<path d="M42 63h16" stroke="${ink}" stroke-width="3"/><path d="M38 78q12 14 24 0" fill="none" stroke="${ink}" stroke-width="2.5"/><circle cx="50" cy="86" r="4" fill="#c22f25"/>`,
  bhaiya: `${head("#1c4e9d")}<path d="M27 46q-2-28 24-28 24 0 22 27l-5-10q-14 4-22-3-10 3-14 6z" fill="${ink}"/><path d="M33 46h15v9q-7 5-14 0zM52 46h15v9q-7 5-14 0zM47 48h6" fill="${ink}" stroke="${ink}" stroke-width="2"/><path d="M41 63q9 8 18 0" fill="#fff" stroke="${ink}" stroke-width="2"/>`,
  maam: `${head("#c22f25")}<circle cx="50" cy="18" r="10" fill="#8d9aa3"/><path d="M28 50q-2-28 22-28t22 28q-6-16-22-16T28 50z" fill="#8d9aa3"/>${eyes}<g fill="none" stroke="${ink}" stroke-width="2.5"><circle cx="40" cy="52" r="8"/><circle cx="60" cy="52" r="8"/><path d="M48 52h4M43 66h14"/></g>`,
  aunty: `${head("#17794a")}<path d="M27 56q-5-36 23-36t23 36q1 12-4 16 2-26-19-34-21 8-19 34-5-4-4-16z" fill="${ink}"/>${eyes}<circle cx="50" cy="42" r="3" fill="#c22f25"/><path d="M38 45q3-4 7-1M55 42q4-3 8 0" fill="none" stroke="${ink}" stroke-width="2"/><ellipse cx="50" cy="64" rx="5" ry="4" fill="#8f1c14"/><circle cx="29" cy="62" r="3" fill="#f3b90c"/><circle cx="71" cy="62" r="3" fill="#f3b90c"/>`,
  own: `${head("#5a3f9e")}<path d="M29 46q-1-24 21-24t21 24q-4-9-8-11-13 5-26 0-5 3-8 11z" fill="${ink}"/>${eyes}<path d="M41 62q9 9 18 0" fill="none" stroke="${ink}" stroke-width="3"/><path d="M50 82l2.600 5.300 5.800.8-4.200 4.100 1 5.800-5.200-2.800-5.200 2.800 1-5.800-4.200-4.100 5.800-.8z" fill="#f3b90c"/>`,
  station: `${head("#4a5b67")}<path d="M26 38h48l-4-14q-20-8-40 0z" fill="${ink}"/><rect x="26" y="36" width="48" height="6" rx="2" fill="#c22f25"/>${eyes}<path d="M40 61q10-6 20 0-10 4-20 0z" fill="${ink}"/><path d="M60 72l22-9v18l-22-6z" fill="#f3b90c" stroke="${ink}" stroke-width="2"/>`,
};
export const face = id => `<svg viewBox="0 0 100 100" aria-hidden="true">${FACES[id] || FACES.coach}</svg>`;
