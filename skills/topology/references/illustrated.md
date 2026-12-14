# Illustrated mode

- Use a light graph-paper canvas across the full document width, not a centered 80%-width frame.
- Fill semantic regions at 8–16% opacity with `fill-opacity` or `rgba()`, never group opacity.
- Use 64px icon tiles with 36–40px artwork and a label below each tile.
- Draw paths and arrowheads in `#475569` at `0.72` opacity, node-card borders fully opaque near `#64748b`, and connector labels darker and fully opaque.
- Keep that connector color and opacity. If a crossing falls below 3:1 contrast, lighten or reroute around that background instead.
- Center the visible artwork, not just its viewBox, with explicit geometry instead of CSS transforms on `<use>`.
  Correct asymmetric art optically and check both axes within 1px.

## Icons

- Collect the real SVG for every recognizable product before layout: `awsicons.dev` for AWS and `svgl.app` for other brands.
  If the library lacks it, check the product's official source.
- Inline the original `viewBox`, paths, and definitions in a local `<symbol>`, renaming colliding IDs. No external images or runtime requests.
- Put each symbol's source URL in an adjacent HTML comment. Keep its aspect ratio and brand colors unless the design system calls for monochrome.
- If no official SVG exists, draw a simple generic glyph. Never redraw a known logo from memory, substitute a category glyph without checking,
  or claim a source for hand-drawn work.
