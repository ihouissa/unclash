// design.tokens.json -> src/tokens.css. Do not edit the output.
import fs from 'node:fs';
const { color } = JSON.parse(fs.readFileSync('design.tokens.json'));
const names = Object.keys(color.light), rows = g => names.map(k => `  --c-${k}: ${g[k].$value};`).join('\n');
fs.writeFileSync('src/tokens.css', `/* Made by scripts/tokens.mjs from design.tokens.json. Import it before the family files: it clears the Tailwind names. */
:root {
${rows(color.light)}
}
:root[data-theme="dark"] {
${rows(color.dark)}
}
@media (prefers-color-scheme: dark) { :root[data-theme="auto"] {
${rows(color.dark)}
} }
@theme inline {
  --color-*: initial;
  --color-transparent: transparent;
  --color-current: currentColor;
${names.map(n => `  --color-${n}: var(--c-${n});`).join('\n')}
  --radius-*: initial;
  --text-*: initial;
}
`);
