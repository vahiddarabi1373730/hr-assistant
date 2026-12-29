import { Link } from 'react-router';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardHeader } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { type EmployerJobInfo } from '@/lib/api';
import { count, sources, statuses, jobKey } from './employer-job-utils';
import { JobTitle, EmptyJobs, type CollectionActionProps, CollectionAction } from './employer-job-shared';

export function JobsList({
	jobs,
	actionFor
}: {
	jobs: EmployerJobInfo[];
	actionFor: (job: EmployerJobInfo) => CollectionActionProps;
}) {
	if (!jobs.length) return <EmptyJobs />;
	const active = jobs.filter(job => job.status === 'active').length;
	return (
		<Card size="sm">
			<CardHeader>
				<p className="text-sm text-muted-foreground">
					{count.format(active)} آگهی فعال
					{active < jobs.length ? ` از ${count.format(jobs.length)} آگهی` : ''}
				</p>
			</CardHeader>
			<CardContent>
				<div className="overflow-hidden rounded-lg border">
					<Table scrollable aria-label="آگهی‌های من" className="min-w-180">
						<TableHeader className="bg-muted">
							<TableRow>
								{['عنوان آگهی', 'منبع', 'وضعیت', 'رزومهٔ ارسالی', 'فایل دریافت‌شده', 'عملیات'].map(
									label => (
										<TableHead key={label} scope="col" className="px-3 text-start">
											{label}
										</TableHead>
									)
								)}
							</TableRow>
						</TableHeader>
						<TableBody>
							{jobs.map(job => (
								<TableRow key={jobKey(job)}>
									<TableCell className="min-w-52 px-3 py-3 whitespace-normal">
										<Link
											to={jobKey(job)}
											className="font-medium text-primary hover:underline focus-visible:underline">
											<JobTitle title={job.title} />
										</Link>
									</TableCell>
									<TableCell className="px-3">
										<Badge variant="secondary">{sources[job.source]}</Badge>
									</TableCell>
									<TableCell className="px-3">
										<Badge variant={job.status === 'active' ? 'secondary' : 'outline'}>
											{statuses[job.status]}
										</Badge>
									</TableCell>
									<TableCell className="px-3 tabular-nums">
										{job.expected === null ? (
											<span className="text-muted-foreground">نامشخص</span>
										) : (
											count.format(job.expected)
										)}
									</TableCell>
									<TableCell className="px-3 tabular-nums">{count.format(job.collected)}</TableCell>
									<TableCell className="min-w-36 px-3 py-3">
										<CollectionAction {...actionFor(job)} />
									</TableCell>
								</TableRow>
							))}
						</TableBody>
					</Table>
				</div>
			</CardContent>
		</Card>
	);
}
