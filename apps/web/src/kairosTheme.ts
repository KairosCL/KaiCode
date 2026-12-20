import { parseThemeFile } from "@t3tools/shared/themeFile";

import kairosThemeFile from "./kairosTheme.json";

// KaiCode ships this theme file built in. Keep it a theme file so it can be re-exported from the editor.
export const KAIROS_THEME = parseThemeFile(kairosThemeFile);
