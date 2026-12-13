# CLAUDE.md

## Project Overview

Pandoc-based personal website deployed to GitHub Pages. Features a resume page with Typst PDF generation and a writing section for blog posts.

**This repo is public.** Nothing private goes in it: no household name, host or address. A push to main deploys; run `make check` first.

## Development Commands

```bash
make check      # Build from nothing, then look for dead links and private text
make all        # Build entire site to _site/
make serve      # Clean, build, and serve locally at http://localhost:8000
make clean      # Remove _site/ directory
make resume     # Build resume HTML + PDF only
make writing    # Build writing section only
make pages      # Build homepage only
make assets     # Copy CSS to _site/
```

## Architecture

- **Content**: Markdown files with YAML frontmatter (`index.md`, `resume/index.md`, `writing/*/index.md`)
- **Templates**: Pandoc HTML templates in `templates/` using `$variable$` syntax
- **Styling**: CSS in `css/`, linked via `--css` flags in Makefile
- **Build**: Makefile orchestrates Pandoc for HTML and Typst for PDF generation
- **Deploy**: GitHub Actions workflow builds on push to main and deploys to GitHub Pages

## Adding New Writing Posts

1. Create `writing/<slug>/index.md` with YAML frontmatter containing `title`
2. Add link to `writing/index.md`
3. Run `make writing` to build

## Local Development Workflow

`make serve` rebuilds and serves at http://localhost:8000.

**Important**: Don't open `_site/index.html` directly via `file://` — absolute paths like `/css/main.css` won't resolve. Always use a local server.

## Pandoc + HTML Notes

When mixing raw HTML with Markdown (e.g., for custom layouts):

- **Add blank lines** around HTML blocks — Pandoc needs them to parse correctly
- Use `hide-nav: true` in frontmatter to hide navigation on specific pages
- Raw HTML classes (like `class="hero"`) pass through to output and can be styled via CSS
