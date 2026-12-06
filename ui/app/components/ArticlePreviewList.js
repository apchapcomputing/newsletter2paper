'use client'

import { Collapse, Skeleton } from '@mui/material'

const squash = (text) => String(text || '').toLowerCase().replace(/[^a-z0-9]/g, '')

const formatDate = (dateString) => {
    const date = new Date(dateString)
    return Number.isNaN(date.getTime()) ? '' : date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
}

/**
 * What one publication would print: an inline summary for the row's single line (a count that
 * toggles the list, a quiet "No articles" note, a skeleton or an error) The list itself is the
 * named `ArticleList` export, which the row lays out under its header.
 *
 * `skipped` are subscriber-only posts the API left out (truncated previews of paid posts); they are
 * mentioned, never printed.
 */
export default function ArticlePreviewList({ publication, articles, skipped = [], status = 'loaded', error, windowLabel = 'this window', expanded = false, onToggle, onRetry }) {
    const name = publication?.title || publication?.name || 'this publication'

    if (status === 'loading') {
        return <Skeleton variant="text" width={110} height={20} aria-label="Loading articles" />
    }

    // Not asked yet (the paper is still being saved): say so rather than spinning or claiming zero.
    if (status === 'waiting') {
        return <span className="n2p-pub__note">Articles appear once the paper is saved</span>
    }

    const skippedNote = skipped.length > 0 && (
        <span className="n2p-pub__note" title={skipped.map(a => a.title).join('\n')}>
            {skipped.length} subscriber-only post{skipped.length !== 1 ? 's' : ''} skipped
        </span>
    )

    const again = onRetry && (
        <>
            {' · '}
            <button type="button" className="n2p-pub__retry" onClick={onRetry}>{status === 'error' ? 'Try again' : 'Check again'}</button>
        </>
    )

    if (!articles || articles.length === 0) {
        if (status === 'error' || error) {
            return <span className="n2p-pub__note n2p-pub__note--error" role="alert" title={error}>Couldn&apos;t load articles{again}</span>
        }
        if (skipped.length > 0) {
            // Only paid posts: the summary opens the list of their titles.
            return (
                <button
                    type="button"
                    className="n2p-pub__count"
                    aria-expanded={expanded}
                    aria-label={`${expanded ? 'Hide' : 'Show'} ${skipped.length} subscriber-only post${skipped.length !== 1 ? 's' : ''} skipped from ${name}`}
                    onClick={onToggle}
                >
                    No full articles {windowLabel} · {skipped.length} subscriber-only skipped
                </button>
            )
        }
        return <span className="n2p-pub__note">No articles {windowLabel}{again}</span>
    }

    return (
        <span className="n2p-pub__sum">
            <button
                type="button"
                className="n2p-pub__count"
                aria-expanded={expanded}
                aria-label={`${expanded ? 'Hide' : 'Show'} ${articles.length} article${articles.length !== 1 ? 's' : ''} from ${name}`}
                onClick={onToggle}
            >
                {articles.length} article{articles.length !== 1 ? 's' : ''}
            </button>
            {skippedNote && <> · {skippedNote}</>}
        </span>
    )
}

/** The expanded article list; the row renders it under its header, outside the toggle's click area. */
export function ArticleList({ publication, articles, skipped = [], expanded = false }) {
    const name = publication?.title || publication?.name || ''
    const hasArticles = articles && articles.length > 0
    if (!hasArticles && skipped.length === 0) return null
    return (
        <>
            <Collapse in={expanded} className="n2p-pub__list">
                {hasArticles && <ul className="n2p-arts">
                    {articles.map((article, index) => (
                        <li key={article.id || index} className="n2p-art">
                            <a className="n2p-art__title" href={article.content_url} target="_blank" rel="noopener noreferrer">
                                {article.title}
                            </a>
                            <div className="n2p-art__meta">
                                {article.author && squash(article.author) !== squash(name) && <span>By {article.author}</span>}
                                {article.date_published && <span className="n2p-art__date">{formatDate(article.date_published)}</span>}
                            </div>
                            {article.subtitle && <p className="n2p-art__excerpt">{article.subtitle}</p>}
                        </li>
                    ))}
                </ul>}
                {skipped.length > 0 && (
                    <div className="n2p-arts__skipped">
                        <p className="n2p-pub__note">Subscriber-only, left out:</p>
                        <ul className="n2p-arts">
                            {skipped.map((article, index) => (
                                <li key={article.id || index} className="n2p-art">
                                    <a className="n2p-art__title" href={article.content_url} target="_blank" rel="noopener noreferrer">
                                        {article.title}
                                    </a>
                                </li>
                            ))}
                        </ul>
                    </div>
                )}
            </Collapse>
        </>
    )
}
