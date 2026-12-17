# Vendored front-end libraries

Copied into the repo so the app needs no build step and no CDN at runtime. Do not edit these files;
to update one, download the new pinned version from the URL pattern below, replace the file, and
update this table (version and SHA-256).

| File | Library | Version | Licence | Source |
|---|---|---|---|---|
| `htmx.min.js` | htmx | 2.0.11 | 0BSD | `https://cdn.jsdelivr.net/npm/htmx.org@<version>/dist/htmx.min.js` |
| `htmx-ext-sse.min.js` | htmx SSE extension | 2.2.4 | none stated (see below) | `https://cdn.jsdelivr.net/npm/htmx-ext-sse@<version>/dist/sse.min.js` |
| `bootstrap.min.css` | Bootstrap | 5.3.9 | MIT | `https://cdn.jsdelivr.net/npm/bootstrap@<version>/dist/css/bootstrap.min.css` |
| `bootstrap.bundle.min.js` | Bootstrap (with Popper) | 5.3.9 | MIT | `https://cdn.jsdelivr.net/npm/bootstrap@<version>/dist/js/bootstrap.bundle.min.js` |
| `lucide/<name>.svg` | Lucide icons (`lucide-static`) | 0.460.0 | ISC (`lucide/LICENSE`) | `https://cdn.jsdelivr.net/npm/lucide-static@<version>/icons/<name>.svg` |
| `fonts/inter-*.woff2` | Inter (`@fontsource-variable/inter`) | 5.3.2 | OFL 1.1 (`fonts/Inter-LICENSE.txt`) | `https://cdn.jsdelivr.net/npm/@fontsource-variable/inter@<version>/files/<name>.woff2` |
| `fonts/fraunces-*.woff2` | Fraunces (`@fontsource-variable/fraunces`) | 5.3.2 | OFL 1.1 (`fonts/Fraunces-LICENSE.txt`) | `https://cdn.jsdelivr.net/npm/@fontsource-variable/fraunces@<version>/files/<name>.woff2` |
| `fonts/jetbrains-mono-*.woff2` | JetBrains Mono (`@fontsource-variable/jetbrains-mono`) | 5.3.1 | OFL 1.1 (`fonts/JetBrainsMono-LICENSE.txt`) | `https://cdn.jsdelivr.net/npm/@fontsource-variable/jetbrains-mono@<version>/files/<name>.woff2` |

SHA-256:

```
d6fdc75f204e6bdefa99b69bf1e6d4ac69b8a364f77929f45c13476b4000f717  htmx.min.js
98a46496de0c3605fbffdce9167ba427bdd9553184f83f149c261891a92c0136  htmx-ext-sse.min.js
9caac977a0af0c2229abd397eee3345899c4020da2a1a0b711c1cc543fe3719d  bootstrap.min.css
4ad2ad30a7df1fa0a615c4cfeb1aeffbe92019a8dff0262c99464acbd56dca5c  bootstrap.bundle.min.js
```

**Kept by decision (owner, 2026-12-05):** the SSE extension states no licence (npm, its repository and the file itself, checked 2026-12-05), while htmx itself is 0BSD. It is the htmx team's official, maintained extension, published for this use; the risk was judged negligible.

**Lucide icons:** only the icons the design uses, one SVG file each, with the licence beside them. Their SHA-256 sums are in `lucide/SHA256SUMS`; a test checks them. To add an icon, download it from the same version, then run `sha256sum *.svg > SHA256SUMS` in `lucide/`.

**Fonts:** variable fonts, the latin and latin-ext subsets only; `app.css` loads them with `@font-face` and a `unicode-range` each, so a page fetches latin-ext only when it shows such a letter. Their SHA-256 sums are in `fonts/SHA256SUMS`; a test checks them. To update, download the same file names from the new version, then run `sha256sum *.woff2 > SHA256SUMS` in `fonts/`.
