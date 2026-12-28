# Asterlane presentation sources

Edit the files referenced by `mac/presentation13/template.html` in a development copy. From the repository root, regenerate the Mac interface and check that the output matches the sources.

```sh
python3 -IB mac/presentation13/build.py
python3 -IB mac/presentation13/build.py --check
```

The desktop loads the generated `mac/index.html`. Do not edit it directly. Keep a clean checkout for the [release checks](../../docs/release.md), which verify every source file against the reviewed inventory.

The template determines stylesheet order and shared script scope. The `views/` files supply markup and `styles/` supplies stylesheets. The `scripts/model.js` module handles validation and escaping. The `scripts/shell.js` file handles bridge messages and refresh. Reuse `mac/permission121.js` for permission evidence. The browser companion uses separate files in `asterlane/static/`.

## Reopened review · narrow window

Observation. At 405 px the second row of actions is centered in a fixed 54 px box. It clips the first row at the window boundary. Operators must reach every action while retaining overview context.

Revision 1. Hiding Exit, shrinking targets or rearranging tab order harms accessibility. Let the header grow with its controls, preserving 54 px when content fits. Keep the fixed-width brand independent of the row and retain the existing sidebar. Measure each button relative to both header edges in both themes and include the pin label with more characters.

Revision 2. An unrestricted header selector also touches the services map and the compact widget. Limit automatic height and vertical padding to the direct desktop header. Test stacking, focus through refresh, memory/chart alignment, overflow, compact mode and wide layouts. Revert only this rule and regenerate if adverse effects appear. A fixed vertical offset for the sidebar is still appropriate because its logo occupies a separate column.

## Printer visibility review

Brief. Network operators lose a discovered printer when choosing a router band. A nested disclosure can hide the only path to its record. Keep a visible printer shortcut above the band evidence and a separate map group for services without a confirmed link. Selecting an address opens its exact profile.

Revision 1. Count addressed associations before pagination. Show reported, addressed and unresolved differences only from available data. Never infer a link from a shared vendor or a configured queue. Preserve the original service title in the profile. Check the seven-to-six case, known-band transition, empty reports and escaped input.

Revision 2. Separate unconfirmed printer controls from plotted association edges and the pager. Preserve keyboard focus across refresh, historical context, search and both themes. Test narrow and wide layouts and the exact jump without changing any collector or installed build. Roll back by reverting these presentation files and the focused test.

## Wireless classifications

Network → Wireless devices shows router Wi-Fi addresses together with printers marked wireless by the operator. An owner-only `printer-links.json` under Asterlane Application Support can contain a `wireless` list of printer UUIDs in 32-digit lowercase hexadecimal form. Exclude this private file from distribution. Discovery requires a matching unique local queue and printer advertisement. Removing the entry revokes the note on the next discovery cycle. Stored frames retain the classification observed at capture time.

The map preserves neighboring devices on selection. Band views may also show marked wireless printers as context without assigning them to either radio. Only router reports count toward band totals. An explicit wired report overrides the note and the profile shows the conflict.
