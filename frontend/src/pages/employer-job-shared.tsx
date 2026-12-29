import { Progress } from '@base-ui/react/progress';
import { cn } from 'cn';
import { useState } from 'react';
import { FileText, FolderOpen, RefreshCw } from 'lucide-react';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import {
	Dialog,
	DialogContent,
	DialogDescription,
	DialogHeader,
	DialogTitle,
	DialogTrigger
} from '@/components/ui/dialog';
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from '@/components/ui/empty';
import { Spinner } from '@/components/ui/spinner';
import { type EmployerJobInfo } from '@/lib/api';

import { count, percent, isCollecting } from './employer-job-utils';

const collectionMessages = {
	starting: 'در حال باز کردن پنل جاب‌ویژن…',
	waiting_for_login: 'در پنجرهٔ جاب‌ویژن وارد حساب کارفرمایی شوید.',
	collecting: 'در حال دریافت رزومه‌ها…',
	saving: 'در حال بررسی و ذخیرهٔ فایل‌ها…',
	finished: 'دریافت رزومه‌ها کامل شد.',
	failed: 'دریافت کامل نشد. دوباره تلاش کنید.'
};

export function JobTitle({ title }: { title: string }) {
	const bilingual = title.match(/^(.+?)\s+(\([\x20-\x7e]+\))$/u);
	return bilingual ? (
		<>
			<bdi>{bilingual[1]}</bdi>{' '}
			<bdi dir="ltr" className="inline-block max-w-full">
				{bilingual[2]}
			</bdi>
		</>
	) : (
		<bdi>{title}</bdi>
	);
}

export function EmptyJobs({ resumes = false }: { resumes?: boolean }) {
	return (
		<Empty className="border">
			<EmptyHeader>
				<EmptyMedia variant="icon">{resumes ? <FileText /> : <FolderOpen />}</EmptyMedia>
				<EmptyTitle>{resumes ? 'هنوز فایل رزومه‌ای دریافت نشده' : 'هنوز آگهی‌ای دریافت نشده'}</EmptyTitle>
				<EmptyDescription>
					{resumes
						? 'فایل‌های دریافت‌شده برای این آگهی اینجا نمایش داده می‌شوند.'
						: 'آگهی‌های کارفرمایی که به حساب شما وصل شوند، اینجا نمایش داده می‌شوند.'}
				</EmptyDescription>
			</EmptyHeader>
		</Empty>
	);
}

export type CollectionActionProps = {
	job: EmployerJobInfo;
	busy: boolean;
	pending: boolean;
	error?: string;
	onCollect: (job: EmployerJobInfo) => void;
};

export function CollectionAction({ job, busy, pending, error, onCollect }: CollectionActionProps) {
	const [open, setOpen] = useState(false);
	const running = pending || isCollecting(job);
	const disabled = !running && (busy || !job.collection_available);
	const phase = pending ? 'starting' : job.collection_state;
	const progress = pending ? null : job.collection_progress;
	const finished = phase === 'finished';
	const saving = phase === 'saving';
	const measured = progress && progress.total > 0 ? progress : null;
	const fileCount = measured
		? `${count.format(measured.downloaded)} از ${count.format(measured.total)} فایل`
		: undefined;
	const message =
		finished && progress?.total === 0
			? 'رزومه‌ای برای این آگهی ارسال نشده است.'
			: phase
				? collectionMessages[phase]
				: null;
	const failure = running ? undefined : (error ?? (phase === 'failed' ? collectionMessages.failed : undefined));
	const unavailable =
		!job.collection_available && !phase
			? job.source === 'jobvision'
				? 'در اجرای محلی در دسترس است.'
				: 'جمع‌آوری این منبع در دسترس نیست.'
			: null;
	const summary = failure ?? (finished ? message : unavailable);
	return (
		<Dialog open={open} onOpenChange={setOpen}>
			<div className="flex flex-col items-start gap-1.5">
				<DialogTrigger
					render={<Button variant="outline" size="sm" />}
					disabled={disabled}
					onClick={() => {
						if (!running && !disabled) onCollect(job);
					}}>
					{running ? (
						<Spinner data-icon="inline-start" aria-hidden="true" className="motion-reduce:animate-none" />
					) : (
						<RefreshCw data-icon="inline-start" />
					)}
					{running ? 'مشاهدهٔ پیشرفت' : 'دریافت رزومه‌های آگهی'}
				</DialogTrigger>
				{!open && summary ? (
					<p
						role="status"
						className={cn(
							'max-w-52 whitespace-normal text-xs leading-5',
							failure ? 'text-destructive' : 'text-muted-foreground'
						)}>
						{summary}
					</p>
				) : null}
			</div>
			<DialogContent
				dir="rtl"
				className="max-h-[85dvh] overflow-y-auto text-start sm:max-w-md motion-reduce:animate-none">
				<DialogHeader className="pe-8">
					<DialogTitle>جمع‌آوری رزومه‌ها</DialogTitle>
					<DialogDescription className="wrap-anywhere">
						<JobTitle title={job.title} />
					</DialogDescription>
				</DialogHeader>
				{failure ? (
					<Alert variant="destructive">
						<AlertDescription className="text-start">{failure}</AlertDescription>
					</Alert>
				) : (
					<div className="flex flex-col gap-3 rounded-lg border bg-muted/25 p-4">
						<p role="status" className="font-semibold">
							{message}
						</p>
						{running || (finished && measured) ? (
							<Progress.Root
								aria-label="پیشرفت دریافت رزومه‌ها"
								aria-valuetext={saving ? undefined : fileCount}
								max={measured?.total}
								value={saving ? null : (measured?.downloaded ?? null)}>
								<Progress.Track className="h-2 w-full overflow-hidden rounded-full bg-secondary">
									<Progress.Indicator className="h-full rounded-full bg-primary data-indeterminate:w-1/3 motion-safe:data-indeterminate:animate-pulse" />
								</Progress.Track>
							</Progress.Root>
						) : null}
						{measured ? (
							<div className="flex flex-wrap justify-between gap-2 text-xs text-muted-foreground tabular-nums">
								<span>{fileCount}</span>
								{saving ? null : <span>{percent.format(measured.downloaded / measured.total)}</span>}
							</div>
						) : null}
					</div>
				)}
			</DialogContent>
		</Dialog>
	);
}
