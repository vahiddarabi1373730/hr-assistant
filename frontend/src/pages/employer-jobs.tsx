import { Progress } from '@base-ui/react/progress';
import { cn } from 'cn';
import { useEffect, useRef, useState } from 'react';
import { ArrowDown, ArrowRight, Download, ExternalLink } from 'lucide-react';
import { Link, useParams } from 'react-router';
import { useAuth } from '@/auth';
import { HR_Input } from '@/components/hr-input';
import { TablePagination } from '@/components/table-pagination';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button, buttonVariants } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Spinner } from '@/components/ui/spinner';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import {
	ApiError,
	collectEmployerJob,
	downloadEmployerResume,
	fetchEmployerJob,
	fetchEmployerJobs,
	ingestEmployerResume,
	persianError,
	rankEmployerResumes,
	type EmployerJob,
	type EmployerJobInfo,
	type EmployerRankingProgress,
	type EmployerResume
} from '@/lib/api';
import { parseStatusLabel } from '@/lib/profile';
import { useTablePage } from '@/lib/table-pagination';

import { count, percent, sources, statuses, jobsPath, isCollecting, jobKey, loadSelection, saveSelection } from './employer-job-utils';
import { JobTitle, EmptyJobs, type CollectionActionProps, CollectionAction } from './employer-job-shared';
import { JobsList } from './employer-jobs-list';
import { SelectedCandidates } from './selected-candidates';

const score = new Intl.NumberFormat('fa-IR', { maximumFractionDigits: 3 });
function isRanking(job: EmployerJob) {
	const state = job.ranking_progress?.state;
	return state === 'loading_requirements' || state === 'running' || state === 'waiting_for_provider';
}

function ResumeCounts({ job }: { job: EmployerJobInfo }) {
	return (
		<dl className="grid grid-cols-2 gap-4 text-start tabular-nums">
			<div>
				<dt className="text-xs text-muted-foreground">رزومهٔ ارسالی</dt>
				<dd className="mt-1 font-semibold text-foreground">
					{job.expected === null ? (
						<span className="text-xs font-normal text-muted-foreground">نامشخص</span>
					) : (
						count.format(job.expected)
					)}
				</dd>
			</div>
			<div>
				<dt className="text-xs text-muted-foreground">فایل دریافت‌شده</dt>
				<dd className="mt-1 font-semibold text-foreground">{count.format(job.collected)}</dd>
			</div>
		</dl>
	);
}

const rankingMessages = {
	loading_requirements: 'در حال دریافت نیازمندی‌های آگهی',
	running: 'در حال تحلیل رزومه‌ها',
	waiting_for_provider: 'سقف موقت مصرف پر شده است. تحلیل خودکار ادامه پیدا می‌کند.',
	paused: 'پیشرفت تحلیل ذخیره شده است',
	finished: 'تحلیل کامل شد',
	failed: 'پیشرفت تحلیل تا زمان توقف'
};

function RankingProgress({ progress }: { progress: EmployerRankingProgress }) {
	const preparing = progress.state === 'loading_requirements';
	const fileCount = preparing
		? undefined
		: `${count.format(progress.processed)} از ${count.format(progress.total)} رزومه`;
	const ratio = Math.floor((100 * progress.processed) / progress.total) / 100;

	return (
		<Progress.Root
			aria-label="پیشرفت تحلیل رزومه‌ها"
			aria-valuetext={fileCount}
			max={progress.total}
			value={preparing ? null : progress.processed}
			className="grid gap-2 rounded-lg border bg-card px-3 py-2.5 text-sm">
			<div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
				<span role="status" className="text-muted-foreground">
					{rankingMessages[progress.state]}
				</span>
				{fileCount ? (
					<span className="flex items-baseline gap-3 tabular-nums">
						<span className="text-muted-foreground">{fileCount}</span>
						<span className="font-semibold">{percent.format(ratio)}</span>
					</span>
				) : null}
			</div>
			<Progress.Track className="h-2 w-full overflow-hidden rounded-full bg-secondary">
				<Progress.Indicator className="h-full rounded-full bg-primary motion-safe:transition-[width] data-indeterminate:w-1/3 motion-safe:data-indeterminate:animate-pulse" />
			</Progress.Track>
		</Progress.Root>
	);
}

function JobResumes({
	selectionKey,
	job,
	action,
	organizationId,
	onRank
}: {
	job: EmployerJob;
	selectionKey: string;
	action: CollectionActionProps;
	organizationId: string;
	onRank: () => Promise<void>;
}) {
	const [query, setQuery] = useState('');
	const [downloading, setDownloading] = useState<string | null>(null);
	const [downloadError, setDownloadError] = useState(false);
	const [submitting, setSubmitting] = useState(false);
	const [rankingError, setRankingError] = useState<string | null>(null);
	const [selected, setSelected] = useState(() => loadSelection(selectionKey));
	const [saveError, setSaveError] = useState(false);
	const [ingestionMessages, setIngestionMessages] = useState<Record<string, { label: string; error?: boolean }>>({});
	const [ingestionProgress, setIngestionProgress] = useState<{
		processed: number;
		total: number;
	} | null>(null);
	const ingestionRequest = useRef<AbortController | null>(null);
	useEffect(() => () => ingestionRequest.current?.abort(), []);

	const jobRunning = isRanking(job);
	const ranking: EmployerRankingProgress | null =
		submitting && !jobRunning
			? {
					state: 'loading_requirements',
					processed: 0,
					total: job.resumes.length,
					error: null
				}
			: job.ranking_progress;
	const busy = submitting || jobRunning;
	const rankingLabel = busy
		? 'در حال تحلیل…'
		: ranking?.state === 'paused' || (ranking?.state === 'failed' && ranking.processed > 0)
			? 'ادامهٔ تحلیل'
			: 'تحلیل و مرتب‌سازی';
	const rankingFailure =
		rankingError ??
		(ranking?.state === 'failed'
			? ranking.error === 'requirements_unavailable'
				? 'نیازمندی‌های این آگهی از منبع در دسترس نیست.'
				: ranking.error === 'rate_limited'
					? 'سقف مصرف سرویس پر شده است. بعد از بازنشانی سهمیه، تحلیل را ادامه دهید.'
					: 'تحلیل کامل نشد. دوباره تلاش کنید.'
			: null);
	const sorted = job.resumes.some(resume => typeof resume.similarity === 'number');
	const search = query.trim().toLocaleLowerCase();
	const { rows, page, pageCount, setPage } = useTablePage(
		job.resumes.filter(resume => resume.name.toLocaleLowerCase().includes(search))
	);
	const selectedResumes = job.resumes.filter(resume => selected.has(resume.id));
	const selectedOnPage = rows.filter(resume => selected.has(resume.id)).length;
	const allOnPageSelected = rows.length > 0 && selectedOnPage === rows.length;
	const ingesting = ingestionProgress !== null && ingestionProgress.processed < ingestionProgress.total;

	function selectResumes(ids: string[], checked: boolean) {
		const batch = new Set(selected);
		const saved = loadSelection(selectionKey);
		for (const id of ids) {
			if (checked) {
				batch.add(id);
				saved.add(id);
			} else {
				batch.delete(id);
				saved.delete(id);
			}
		}
		setSelected(batch);
		setSaveError(!saveSelection(selectionKey, saved));
	}

	async function ingestSelected() {
		if (ingestionRequest.current || selectedResumes.length === 0) return;
		const request = new AbortController();
		ingestionRequest.current = request;
		const total = selectedResumes.length;
		setIngestionProgress({ processed: 0, total });
		setIngestionMessages(previous => ({
			...previous,
			...Object.fromEntries(selectedResumes.map(({ id }) => [id, { label: 'در انتظار تحلیل' }]))
		}));

		try {
			for (const [index, { id }] of selectedResumes.entries()) {
				if (request.signal.aborted) return;
				setIngestionMessages(previous => ({
					...previous,
					[id]: { label: 'در حال ثبت و تحلیل…' }
				}));
				try {
					const { duplicate, job: parsed } = await ingestEmployerResume(
						job,
						id,
						organizationId,
						request.signal
					);
					if (request.signal.aborted) return;
					const error = parsed?.status === 'failed';
					const status = parsed ? parseStatusLabel(parsed.status, parsed.reason) : null;
					const label = duplicate
						? ['قبلاً ثبت شده', status].filter(Boolean).join(' · ')
						: (status ?? 'ثبت شده در فهرست رزومه‌ها');
					setIngestionMessages(previous => ({
						...previous,
						[id]: { label, error }
					}));
					if (!error) {
						// Completing an import clears the batch selection but keeps the saved candidate.
						setSelected(previous => {
							const next = new Set(previous);
							next.delete(id);
							return next;
						});
					}
				} catch (cause) {
					if (request.signal.aborted) return;
					setIngestionMessages(previous => ({
						...previous,
						[id]: { label: persianError(cause), error: true }
					}));
				}
				setIngestionProgress({ processed: index + 1, total });
			}
		} finally {
			ingestionRequest.current = null;
		}
	}

	async function analyze() {
		setSubmitting(true);
		setRankingError(null);
		try {
			await onRank();
			setPage(0);
		} catch (cause) {
			setRankingError(persianError(cause));
		} finally {
			setSubmitting(false);
		}
	}

	async function download(resume: EmployerResume) {
		setDownloading(resume.id);
		setDownloadError(false);
		try {
			await downloadEmployerResume(job, resume);
		} catch {
			setDownloadError(true);
		} finally {
			setDownloading(null);
		}
	}

	return (
		<>
			<div className="flex flex-wrap items-center justify-between gap-4 rounded-lg border bg-card px-4 py-3">
				<div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
					<span>{sources[job.source]}</span>
					<Badge variant={job.status === 'active' ? 'secondary' : 'outline'}>{statuses[job.status]}</Badge>
				</div>
				<ResumeCounts job={job} />
				<div className="flex flex-wrap items-start gap-2">
					<CollectionAction {...action} />
					{job.source === 'jobvision' && /^\d+$/.test(job.id) ? (
						<a
							href={`https://employer.jobvision.ir/jobs/${job.id}/applications`}
							target="_blank"
							rel="noopener noreferrer"
							data-slot="button"
							className={buttonVariants({ variant: 'ghost', size: 'sm' })}>
							<ExternalLink data-icon="inline-start" /> پنل جاب‌ویژن
						</a>
					) : null}
				</div>
			</div>
			{job.resumes.length === 0 ? (
				<EmptyJobs resumes />
			) : (
				<>
					<div className="flex flex-wrap items-center justify-between gap-3">
						<HR_Input
							type="search"
							aria-label="جستجو در نام فایل رزومه"
							placeholder="جستجو در نام فایل رزومه"
							className="max-w-sm"
							value={query}
							onChange={event => {
								setQuery(event.target.value);
								setPage(0);
							}}
						/>
						<Button variant="outline" size="sm" disabled={busy || ingesting} onClick={() => void analyze()}>
							{busy ? (
								<Spinner
									data-icon="inline-start"
									aria-hidden="true"
									className="motion-reduce:animate-none"
								/>
							) : null}
							{rankingLabel}
						</Button>
					</div>
					{ranking && (busy || ranking.processed > 0) ? <RankingProgress progress={ranking} /> : null}
					{rankingFailure ? (
						<Alert variant="destructive">
							<AlertDescription>{rankingFailure}</AlertDescription>
						</Alert>
					) : null}
					{downloadError ? (
						<Alert variant="destructive">
							<AlertDescription>دریافت فایل ممکن نشد. دوباره تلاش کنید.</AlertDescription>
						</Alert>
					) : null}
					<div className="overflow-hidden rounded-lg border bg-card">
						<div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b px-3 py-2.5">
							<div className="flex flex-wrap items-center gap-x-3 gap-y-2">
								<Button
									size="sm"
									disabled={busy || ingesting || selectedResumes.length === 0}
									onClick={() => void ingestSelected()}>
									{ingesting ? <Spinner data-icon="inline-start" aria-hidden="true" /> : null}
									ثبت و تحلیل رزومه‌های انتخاب‌شده
								</Button>
								<span className="text-xs text-muted-foreground tabular-nums">
									{count.format(selectedResumes.length)} فایل انتخاب شده
								</span>
								{selectedResumes.length > 0 && !ingesting ? (
									<Button
										variant="ghost"
										size="xs"
										onClick={() => selectResumes([...selected], false)}>
										پاک کردن انتخاب
									</Button>
								) : null}
							</div>
							<Link
								to="/selected-jobs"
								data-slot="button"
								className={buttonVariants({ variant: 'outline', size: 'sm' })}>
								افراد منتخب
							</Link>
							{saveError && (
								<Alert variant="destructive">
									<AlertDescription>ذخیرهٔ انتخاب در مرورگر ممکن نشد.</AlertDescription>
								</Alert>
							)}
							<Link
								to="/resumes"
								data-slot="button"
								className={buttonVariants({ variant: 'ghost', size: 'sm' })}>
								رزومه‌های دریافت‌شده
							</Link>
							{ingestionProgress ? (
								<p role="status" className="w-full text-xs text-muted-foreground tabular-nums">
									{count.format(ingestionProgress.processed)} از{' '}
									{count.format(ingestionProgress.total)} فایل بررسی شد.
									{ingesting ? ' تا پایان تحلیل در این صفحه بمانید.' : null}
								</p>
							) : null}
						</div>
						<Table aria-label="رزومه‌های دریافتی آگهی">
							<TableHeader>
								<TableRow>
									<TableHead scope="col" className="w-10">
										<Checkbox
											aria-label="انتخاب همهٔ فایل‌های این صفحه"
											className="mx-auto"
											checked={allOnPageSelected}
											indeterminate={selectedOnPage > 0 && !allOnPageSelected}
											disabled={ingesting || rows.length === 0}
											onCheckedChange={checked =>
												selectResumes(
													rows.map(resume => resume.id),
													checked
												)
											}
										/>
									</TableHead>
									<TableHead scope="col" className="text-start">
										فایل رزومه
									</TableHead>
									<TableHead
										scope="col"
										aria-sort={sorted ? 'descending' : undefined}
										className="w-24 text-center sm:w-32">
										<span className="inline-flex items-center gap-1">
											امتیاز تطابق{' '}
											{sorted ? <ArrowDown aria-hidden="true" className="size-3.5" /> : null}
										</span>
									</TableHead>
									<TableHead scope="col" className="w-20 text-center sm:w-24">
										دانلود
									</TableHead>
								</TableRow>
							</TableHeader>
							<TableBody>
								{rows.length ? (
									rows.map(resume => {
										const registered = resume.registration;
										const feedback =
											ingestionMessages[resume.id] ??
											(registered
												? {
														label: parseStatusLabel(registered.status, registered.reason),
														error: registered.status === 'failed'
													}
												: null);
										return (
											<TableRow
												key={resume.id}
												data-state={selected.has(resume.id) ? 'selected' : undefined}>
												<TableCell>
													<Checkbox
														aria-label={`انتخاب ${resume.name}`}
														className="mx-auto"
														checked={selected.has(resume.id)}
														disabled={ingesting}
														onCheckedChange={checked => selectResumes([resume.id], checked)}
													/>
												</TableCell>
												<TableCell className="whitespace-normal [overflow-wrap:anywhere]">
													<bdi>{resume.name}</bdi>
													{feedback ? (
														<p
															className={cn(
																'mt-1 text-xs',
																feedback.error
																	? 'text-destructive'
																	: 'text-muted-foreground'
															)}>
															{feedback.label}
														</p>
													) : null}
												</TableCell>
												<TableCell className="text-center tabular-nums">
													{typeof resume.similarity === 'number' ? (
														score.format(resume.similarity)
													) : (
														<span className="text-xs text-muted-foreground">
															بدون امتیاز
														</span>
													)}
												</TableCell>
												<TableCell className="text-center">
													<Button
														variant="outline"
														size="sm"
														disabled={downloading !== null}
														onClick={() => void download(resume)}
														aria-label={`دانلود ${resume.name}`}>
														{downloading === resume.id ? (
															<Spinner data-icon="inline-start" />
														) : (
															<Download data-icon="inline-start" />
														)}{' '}
														PDF
													</Button>
												</TableCell>
											</TableRow>
										);
									})
								) : (
									<TableRow>
										<TableCell colSpan={4}>فایلی با این نام پیدا نشد.</TableCell>
									</TableRow>
								)}
							</TableBody>
						</Table>
						<TablePagination
							label="صفحه‌بندی رزومه‌ها"
							page={page}
							pageCount={pageCount}
							onPageChange={setPage}
						/>
					</div>
				</>
			)}
		</>
	);
}

type JobsData = { jobs: EmployerJobInfo[] } | { job: EmployerJob } | { error: string };

function EmployerJobs({
	source,
	jobId,
	selectedOnly,
	storageKey,
	organizationId
}: {
	source?: string;
	jobId?: string;
	selectedOnly: boolean;
	storageKey: string;
	organizationId: string;
}) {
	const listTitle = selectedOnly ? 'افراد منتخب' : 'آگهی‌های من';
	const [data, setData] = useState<JobsData | null>(null);
	const [version, setVersion] = useState(0);
	const [pending, setPending] = useState<string | null>(null);
	const [collectionError, setCollectionError] = useState<{ key: string; message: string } | null>(null);
	const running = data && ('jobs' in data ? data.jobs.some(isCollecting) : 'job' in data && isCollecting(data.job));

	useEffect(() => {
		const controller = new AbortController();
		let timer: number | undefined;
		async function load(retry = false) {
			try {
				const value: { job: EmployerJob } | { jobs: EmployerJobInfo[] } =
					source && jobId
						? { job: await fetchEmployerJob(source, jobId, controller.signal) }
						: { jobs: await fetchEmployerJobs(controller.signal) };
				if (controller.signal.aborted) return;
				setData(value);
				if ('jobs' in value ? value.jobs.some(isCollecting) : isCollecting(value.job) || isRanking(value.job)) {
					timer = window.setTimeout(() => void load(true), 2000);
				}
			} catch (error) {
				if (controller.signal.aborted) return;
				if (retry && !(error instanceof ApiError && [401, 403, 404].includes(error.status))) {
					timer = window.setTimeout(() => void load(true), 3000);
					return;
				}
				setData({
					error:
						error instanceof ApiError && error.status === 404
							? 'این آگهی در حساب شما پیدا نشد.'
							: 'دریافت آگهی‌ها ممکن نشد.'
				});
			}
		}
		void load(version > 0);
		return () => {
			controller.abort();
			window.clearTimeout(timer);
		};
	}, [source, jobId, version]);

	async function collect(job: EmployerJobInfo) {
		const key = jobKey(job);
		setPending(key);
		setCollectionError(null);
		try {
			const next = await collectEmployerJob(job);
			setData(
				current =>
					current &&
					('jobs' in current
						? { jobs: current.jobs.map(item => (jobKey(item) === key ? next : item)) }
						: 'job' in current
							? { job: { ...current.job, ...next } }
							: current)
			);
			setVersion(value => value + 1);
		} catch (error) {
			const busy = error instanceof ApiError && error.status === 409;
			setCollectionError({
				key,
				message: busy ? 'جمع‌آوری آگهی دیگری در جریان است.' : 'شروع جمع‌آوری ممکن نشد. دوباره تلاش کنید.'
			});
			if (busy) setVersion(value => value + 1);
		} finally {
			setPending(null);
		}
	}

	async function rank(job: EmployerJob) {
		try {
			const progress = await rankEmployerResumes(job);
			setData(current =>
				current && 'job' in current ? { job: { ...current.job, ranking_progress: progress } } : current
			);
		} catch (error) {
			if (error instanceof ApiError && error.code === 'EMPLOYER_RANKING_IN_PROGRESS')
				setVersion(value => value + 1);
			throw error;
		}
		setVersion(value => value + 1);
	}

	function actionFor(job: EmployerJobInfo): CollectionActionProps {
		const key = jobKey(job);
		return {
			job,
			busy: Boolean(running || pending),
			pending: pending === key,
			error: collectionError?.key === key ? collectionError.message : undefined,
			onCollect: next => void collect(next)
		};
	}

	return (
		<section
			dir="rtl"
			className={`mx-auto flex w-full min-w-0 flex-col gap-4 pb-6 text-start ${jobId ? 'max-w-5xl' : ''}`}>
			{jobId ? (
				<Link
					to={selectedOnly ? '/selected-jobs' : jobsPath}
					data-slot="button"
					className={buttonVariants({
						size: 'sm',
						variant: 'ghost',
						className: 'w-fit'
					})}>
					<ArrowRight data-icon="inline-start" aria-hidden="true" /> {listTitle}
				</Link>
			) : null}
			<h1 className="text-xl font-bold sm:text-2xl">
				{data && 'job' in data ? <JobTitle title={data.job.title} /> : jobId ? 'رزومه‌های آگهی' : listTitle}
			</h1>
			{data === null ? (
				<p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
					<Spinner /> در حال دریافت…
				</p>
			) : 'error' in data ? (
				<Alert variant="destructive">
					<AlertDescription>{data.error}</AlertDescription>
				</Alert>
			) : 'job' in data ? (
				<JobResumes
					selectionKey={`${storageKey}/${jobKey(data.job)}`}
					job={data.job}
					action={actionFor(data.job)}
					organizationId={organizationId}
					onRank={() => rank(data.job)}
				/>
			) : selectedOnly ? (
				<SelectedCandidates jobs={data.jobs} storageKey={storageKey} />
			) : (
				<JobsList jobs={data.jobs} actionFor={actionFor} />
			)}
		</section>
	);
}

export function EmployerJobsPage({ selectedOnly = false }: { selectedOnly?: boolean }) {
	const { me } = useAuth();
	const { source, jobId } = useParams();
	if (!me?.org) return null;
	return (
		<EmployerJobs
			key={`${me.id}/${me.org.id}/${source}/${jobId}`}
			selectedOnly={selectedOnly}
			storageKey={`selected-resumes/${me.id}/${me.org.id}`}
			source={source}
			jobId={jobId}
			organizationId={me.org.id}
		/>
	);
}
