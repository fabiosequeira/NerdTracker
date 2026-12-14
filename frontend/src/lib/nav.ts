// "Back" from a detail page.
//
// The arrow used to be a plain link to "/", which opened a *new* home page on the default tab (Movies)
// and at the top of the list. Now, when the previous page is the library, the arrow does a real
// history back: the browser returns to `/?tab=…` (the tab lives in the URL) and SvelteKit restores the
// scroll position. When there is no library page behind us (link opened directly, page reloaded),
// it falls back to a link to the item's tab.
import type { AfterNavigate } from '@sveltejs/kit';

let cameFromLibrary = false;

/** Called from the root layout's afterNavigate. */
export function trackNavigation(nav: AfterNavigate) {
	cameFromLibrary = nav.from?.route.id === '/' && nav.to?.route.id !== '/';
}

/** Click handler for back links: history back when that lands on the library, else follow the href. */
export function backToLibrary(e: MouseEvent) {
	if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
	if (!cameFromLibrary) return;
	e.preventDefault();
	history.back();
}
