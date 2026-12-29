import type { EmployerJobInfo } from '@/lib/api';

export const count = new Intl.NumberFormat('fa-IR');
export const percent = new Intl.NumberFormat('fa-IR', { style: 'percent', maximumFractionDigits: 0 });
export const sources = { jobvision: 'جاب‌ویژن', jobinja: 'جابینجا' };
export const statuses = {
	active: 'فعال',
	closed: 'بسته‌شده',
	pending: 'در انتظار تأیید',
	draft: 'پیش‌نویس',
	unknown: 'نامشخص'
};

export const jobsPath = '/employer-jobs';

export function isCollecting(job: EmployerJobInfo) {
	return (
		job.collection_state === 'starting' ||
		job.collection_state === 'waiting_for_login' ||
		job.collection_state === 'collecting' ||
		job.collection_state === 'saving'
	);
}

export function jobKey(job: EmployerJobInfo) {
	return `${job.source}/${job.id}`;
}

export function loadSelection(key: string): Set<string> {
	try {
		const ids = JSON.parse(localStorage.getItem(key) ?? '[]');
		if (Array.isArray(ids)) return new Set(ids.filter(id => typeof id === 'string'));
	} catch {
		// Browser storage can be disabled or contain invalid data.
	}
	return new Set();
}

export function saveSelection(key: string, ids: Set<string>) {
	try {
		if (ids.size) localStorage.setItem(key, JSON.stringify([...ids]));
		else localStorage.removeItem(key);
		return true;
	} catch {
		return false;
	}
}
