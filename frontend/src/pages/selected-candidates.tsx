import { useEffect, useState } from 'react';
import { Download, Star, X } from 'lucide-react';
import { Link, useNavigate } from 'react-router';
import { useAuth } from '@/auth';
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button, buttonVariants } from '@/components/ui/button';
/*
import {
	Dialog,
	DialogContent,
	DialogDescription,
	DialogFooter,
	DialogHeader,
	DialogTitle
} from '@/components/ui/dialog';
*/
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from '@/components/ui/empty';
import { Spinner } from '@/components/ui/spinner';
import {
	addEmployerResumeToBoard,
	// addToRole,
	downloadEmployerResume,
	fetchEmployerJob,
	// fetchRoles,
	ingestEmployerResume,
	persianError,
	type EmployerJobInfo,
	/* type PipelineRole, */
	type EmployerResume
} from '@/lib/api';
import { JobTitle } from './employer-job-shared';
import { count, jobKey, jobsPath, loadSelection, saveSelection, sources } from './employer-job-utils';

type Group = {
	job: EmployerJobInfo;
	resumes: EmployerResume[] | null;
};

/* Temporarily disabled job opportunity picker.
function AddToBoard({ job, resume, onClose }: { job: EmployerJobInfo; resume: EmployerResume; onClose: () => void }) {
	const { me } = useAuth();
	const navigate = useNavigate();
	const [roles, setRoles] = useState<PipelineRole[] | null>(null);
	const [roleId, setRoleId] = useState('');
	const [error, setError] = useState('');
	const [busy, setBusy] = useState(false);

	useEffect(() => {
		const request = new AbortController();
		fetchRoles(request.signal)
			.then(({ items }) => {
				if (request.signal.aborted) return;
				const open = items.filter(role => role.status === 'open');
				setRoles(open);
				const matches = open.filter(role => role.title.trim() === job.title.trim());
				if (matches.length === 1) setRoleId(matches[0].id);
			})
			.catch(cause => {
				if (!request.signal.aborted) setError(persianError(cause));
			});
		return () => request.abort();
	}, [job.title]);

	async function submit() {
		if (!me?.org || !roleId || busy) return;
		setBusy(true);
		setError('');
		try {
			const { candidate, job: parsed } = await ingestEmployerResume(
				job,
				resume.id,
				me.org.id,
				new AbortController().signal
			);
			if (!candidate) {
				setError(
					parsed?.status === 'not_a_resume'
						? 'این فایل به‌عنوان رزومه شناسایی نشد.'
						: 'اطلاعات فرد از رزومه دریافت نشد. وضعیت فایل را در «رزومه‌های دریافت‌شده» بررسی کنید.'
				);
				return;
			}
			await addToRole(roleId, candidate.id);
			navigate(`/roles/${roleId}`);
		} catch (cause) {
			setError(persianError(cause));
		} finally {
			setBusy(false);
		}
	}

	return (
		<Dialog
			open
			onOpenChange={open => {
				if (!open && !busy) onClose();
			}}>
			<DialogContent dir="rtl" showCloseButton={!busy} className="text-start sm:max-w-md">
				<DialogHeader>
					<DialogTitle>افزودن به برد جذب</DialogTitle>
					<DialogDescription className="wrap-anywhere">
						<bdi>{resume.name}</bdi> · <JobTitle title={job.title} />
					</DialogDescription>
				</DialogHeader>
				{!roles ? (
					!error && <Spinner aria-label="دریافت فرصت‌ها" />
				) : roles.length ? (
					<>
						<label className="grid gap-2 font-medium">
							فرصت شغلی
							<select
								className="w-full min-w-0 rounded-lg border bg-background px-3 py-2 text-foreground"
								disabled={busy}
								value={roleId}
								onChange={event => setRoleId(event.target.value)}>
								<option value="">فرصت شغلی را انتخاب کنید</option>
								{roles.map(role => (
									<option key={role.id} value={role.id}>
										{role.title}
									</option>
								))}
							</select>
						</label>
						<p className="text-xs leading-6 text-muted-foreground">
							با تأیید، رزومه ثبت و تحلیل می‌شود. اگر پروندهٔ این فرد برای این فرصت بسته شده باشد، دوباره
							باز می‌شود.
						</p>
					</>
				) : (
					<p>برای افزودن فرد به برد، ابتدا در «فرصت‌های شغلی» یک فرصت را باز کنید.</p>
				)}
				{error && (
					<Alert variant="destructive">
						<AlertDescription>{error}</AlertDescription>
					</Alert>
				)}
				<DialogFooter>
					<Button variant="outline" disabled={busy} onClick={onClose}>
						انصراف
					</Button>
					{roles?.length === 0 ? (
						<Link to="/roles" data-slot="button" className={buttonVariants()}>
							فرصت‌های شغلی
						</Link>
					) : (
						<Button disabled={!roleId || busy} onClick={() => void submit()}>
							{busy ? (
								<>
									<Spinner /> در حال ثبت…
								</>
							) : (
								'افزودن و مشاهدهٔ برد جذب'
							)}
						</Button>
					)}
				</DialogFooter>
			</DialogContent>
		</Dialog>
	);
}

*/

function CandidateGroup({ job, resumes, onRemove }: Group & { onRemove: (id: string) => void }) {
	const { me } = useAuth();
	const navigate = useNavigate();
	const [downloading, setDownloading] = useState<string | null>(null);
	const [failed, setFailed] = useState(false);
	const [adding, setAdding] = useState<string | null>(null);
	const [boardError, setBoardError] = useState('');
	// const [selected, setSelected] = useState<EmployerResume | null>(null);

	async function addToBoard(resume: EmployerResume) {
		if (adding || !me?.org) return;
		setAdding(resume.id);
		setBoardError('');
		try {
			if (!resume.registration) {
				await ingestEmployerResume(job, resume.id, me.org.id, new AbortController().signal);
			}
			const application = await addEmployerResumeToBoard(job, resume.id, me.org.id);
			navigate('/board', { state: { applicationId: application.id } });
		} catch (cause) {
			setBoardError(persianError(cause));
		} finally {
			setAdding(null);
		}
	}

	async function download(resume: EmployerResume) {
		setDownloading(resume.id);
		setFailed(false);
		try {
			await downloadEmployerResume(job, resume);
		} catch {
			setFailed(true);
		} finally {
			setDownloading(null);
		}
	}

	return (
		<AccordionItem value={jobKey(job)} className="overflow-hidden rounded-lg border bg-card">
			<div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-s-4 border-primary bg-secondary px-3 py-3 sm:px-4">
				<AccordionTrigger className="min-w-0 flex-1 basis-56 items-center gap-3 py-1 text-start hover:no-underline">
					<span className="min-w-0 flex-1 text-start text-base font-bold wrap-anywhere">
						<JobTitle title={job.title} />
						<span className="mt-1 block text-xs font-normal text-muted-foreground">
							{sources[job.source]}
						</span>
					</span>
					{resumes && (
						<span className="shrink-0 rounded-full bg-background/70 px-3 py-1 text-xs text-sky-200">
							{count.format(resumes.length)} نفر
						</span>
					)}
				</AccordionTrigger>
				<Link
					to={jobKey(job)}
					data-slot="button"
					className={buttonVariants({ size: 'sm', className: 'text-white max-sm:w-full' })}>
					همهٔ رزومه‌های آگهی
				</Link>
			</div>
			<AccordionContent>
				{boardError && (
					<Alert variant="destructive">
						<AlertDescription>{boardError}</AlertDescription>
					</Alert>
				)}
				{failed && (
					<Alert variant="destructive">
						<AlertDescription>دانلود رزومه ممکن نشد.</AlertDescription>
					</Alert>
				)}
				{resumes ? (
					<ul className="divide-y border-t">
						{resumes.map(resume => (
							<li key={resume.id} className="flex items-center gap-2 px-4 py-3 hover:bg-muted sm:ps-8">
								<button
									type="button"
									className="min-w-0 flex-1 rounded-sm py-1 text-start wrap-anywhere hover:underline focus-visible:ring-2 focus-visible:ring-ring"
									title="افزودن به برد جذب"
									// onClick={() => setSelected(resume)}
									disabled={adding !== null}
									onClick={() => void addToBoard(resume)}>
									{adding === resume.id && (
										<Spinner className="me-2 inline-block" aria-label="در حال افزودن به برد جذب" />
									)}
									<bdi>{resume.name}</bdi>
								</button>
								<Button
									size="icon-sm"
									variant="outline"
									aria-label={`دانلود ${resume.name}`}
									disabled={downloading !== null || adding !== null}
									onClick={() => void download(resume)}>
									{downloading === resume.id ? <Spinner /> : <Download />}
								</Button>
								<Button
									size="icon-sm"
									variant="ghost"
									aria-label={`حذف ${resume.name} از منتخب‌ها`}
									title="حذف از منتخب‌ها"
									disabled={adding !== null}
									onClick={() => onRemove(resume.id)}>
									<X />
								</Button>
							</li>
						))}
					</ul>
				) : (
					<p role="alert" className="p-4 text-destructive">
						دریافت رزومه‌های این آگهی ممکن نشد.
					</p>
				)}
			</AccordionContent>
			{/* {selected && <AddToBoard job={job} resume={selected} onClose={() => setSelected(null)} />} */}
		</AccordionItem>
	);
}

export function SelectedCandidates({ jobs, storageKey }: { jobs: EmployerJobInfo[]; storageKey: string }) {
	const [groups, setGroups] = useState<Group[] | null>(null);
	const [saveError, setSaveError] = useState(false);

	useEffect(() => {
		const controller = new AbortController();
		async function load() {
			const selected = jobs
				.map(job => ({ job, ids: loadSelection(`${storageKey}/${jobKey(job)}`) }))
				.filter(({ ids }) => ids.size > 0);
			const result = await Promise.all(
				selected.map(async ({ job, ids }) => {
					try {
						const detail = await fetchEmployerJob(job.source, job.id, controller.signal);
						return { job, resumes: detail.resumes.filter(resume => ids.has(resume.id)) };
					} catch {
						return { job, resumes: null };
					}
				})
			);
			if (!controller.signal.aborted) setGroups(result.filter(group => group.resumes?.length !== 0));
		}
		void load();
		return () => controller.abort();
	}, [jobs, storageKey]);

	if (!groups) return <Spinner role="status" aria-label="دریافت افراد منتخب" />;
	if (!groups.length)
		return (
			<Empty className="border">
				<EmptyHeader>
					<EmptyMedia variant="icon">
						<Star />
					</EmptyMedia>
					<EmptyTitle>هنوز کسی را انتخاب نکرده‌اید</EmptyTitle>
					<EmptyDescription>
						در «آگهی‌های من» یک آگهی را باز کنید و کنار نام فرد موردنظر تیک بزنید.
					</EmptyDescription>
				</EmptyHeader>
				<Link
					to={jobsPath}
					data-slot="button"
					className={buttonVariants({ size: 'sm', className: 'text-white' })}>
					آگهی‌های من
				</Link>
			</Empty>
		);

	function remove(group: Group, id: string) {
		const key = `${storageKey}/${jobKey(group.job)}`;
		const ids = loadSelection(key);
		ids.delete(id);
		const saved = saveSelection(key, ids);
		setSaveError(!saved);
		if (saved)
			setGroups(
				current =>
					current &&
					current
						.map(item =>
							item === group
								? { ...item, resumes: item.resumes?.filter(resume => resume.id !== id) ?? null }
								: item
						)
						.filter(item => item.resumes?.length !== 0)
			);
	}

	return (
		<>
			{saveError && (
				<Alert variant="destructive">
					<AlertDescription>ذخیرهٔ تغییرات ممکن نشد.</AlertDescription>
				</Alert>
			)}
			<Accordion multiple defaultValue={[jobKey(groups[0].job)]} className="flex flex-col gap-3">
				{groups.map(group => (
					<CandidateGroup key={jobKey(group.job)} {...group} onRemove={id => remove(group, id)} />
				))}
			</Accordion>
		</>
	);
}
