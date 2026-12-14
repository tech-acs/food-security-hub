/** Stored light/dark choice (a per-browser convenience); absent means "follow the system". */
export const THEME_KEY = "fsh-theme";

/** Runs before first paint (root layout <head>), so a stored choice never flashes the other theme. */
export const THEME_BOOT = `try{var t=localStorage.getItem("${THEME_KEY}");if(t==="light"||t==="dark")document.documentElement.setAttribute("data-theme",t)}catch(e){}`;
