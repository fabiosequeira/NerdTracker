// Tiny toast store: replaces the blocking `alert()` popups.
import { writable } from 'svelte/store';

export type ToastKind = 'success' | 'error' | 'info';
export interface Toast {
	id: number;
	kind: ToastKind;
	message: string;
}

export const toasts = writable<Toast[]>([]);
let nextId = 1;

export function dismiss(id: number) {
	toasts.update((list) => list.filter((t) => t.id !== id));
}

export function toast(message: string, kind: ToastKind = 'info', ms = 4000) {
	const id = nextId++;
	toasts.update((list) => [...list.slice(-3), { id, kind, message }]);
	setTimeout(() => dismiss(id), kind === 'error' ? Math.max(ms, 6000) : ms);
}
