const Database = require('better-sqlite3');
const fs = require('fs');
const path = require('path');

const dataDir = path.join(__dirname, '..', 'data');
if (!fs.existsSync(dataDir)) {
    fs.mkdirSync(dataDir, { recursive: true });
}

const db = new Database(path.join(dataDir, 'crimson-live-jamie.db'));
db.pragma('journal_mode = WAL');

db.exec(`
    CREATE TABLE IF NOT EXISTS topics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        text TEXT NOT NULL,
        done INTEGER NOT NULL DEFAULT 0,
        sort_order INTEGER NOT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS app_state (
        key TEXT PRIMARY KEY,
        value TEXT
    );

    CREATE INDEX IF NOT EXISTS idx_topics_sort_order ON topics(sort_order);
    CREATE INDEX IF NOT EXISTS idx_topics_done ON topics(done);
`);

const stmts = {
    listTopics: db.prepare(`
        SELECT id, text, done, sort_order, created_at, updated_at
        FROM topics
        ORDER BY sort_order ASC, id ASC
    `),
    insertTopic: db.prepare(`
        INSERT INTO topics (text, done, sort_order) VALUES (?, 0, ?)
    `),
    updateTopic: db.prepare(`
        UPDATE topics
        SET text = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    `),
    deleteTopic: db.prepare(`
        DELETE FROM topics WHERE id = ?
    `),
    setDone: db.prepare(`
        UPDATE topics
        SET done = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    `),
    clearDone: db.prepare(`
        DELETE FROM topics WHERE done = 1
    `),
    getTopic: db.prepare(`
        SELECT id, text, done, sort_order, created_at, updated_at
        FROM topics
        WHERE id = ?
    `),
    getMaxSortOrder: db.prepare(`
        SELECT COALESCE(MAX(sort_order), 0) AS maxSortOrder FROM topics
    `),
    setCurrentTopicId: db.prepare(`
        INSERT INTO app_state (key, value)
        VALUES ('current_topic_id', ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
    `),
    getCurrentTopicId: db.prepare(`
        SELECT value FROM app_state WHERE key = 'current_topic_id'
    `),
    clearCurrentTopicId: db.prepare(`
        DELETE FROM app_state WHERE key = 'current_topic_id'
    `),
    stats: db.prepare(`
        SELECT
            COUNT(*) AS total_topics,
            SUM(CASE WHEN done = 0 THEN 1 ELSE 0 END) AS active_topics,
            SUM(CASE WHEN done = 1 THEN 1 ELSE 0 END) AS done_topics
        FROM topics
    `),
    recentDone: db.prepare(`
        SELECT id, text, done, sort_order, created_at, updated_at
        FROM topics
        WHERE done = 1
        ORDER BY updated_at DESC, id DESC
        LIMIT ?
    `),
};

function normalizeTopic(row) {
    if (!row) return null;
    return {
        ...row,
        done: Boolean(row.done),
    };
}

function listTopics() {
    return stmts.listTopics.all().map(normalizeTopic);
}

function getCurrentTopicId() {
    const row = stmts.getCurrentTopicId.get();
    if (!row || row.value == null || row.value === '') return null;
    const id = Number(row.value);
    return Number.isFinite(id) ? id : null;
}

function setCurrentTopicId(topicId) {
    if (topicId == null) {
        stmts.clearCurrentTopicId.run();
        return null;
    }
    stmts.setCurrentTopicId.run(String(topicId));
    return topicId;
}

function getCurrentTopic() {
    const currentId = getCurrentTopicId();
    return currentId ? normalizeTopic(stmts.getTopic.get(currentId)) : null;
}

function computeFallbackCurrentTopicId(topics) {
    const firstActive = topics.find((topic) => !topic.done);
    return firstActive ? firstActive.id : topics[0]?.id || null;
}

function ensureCurrentTopicId() {
    const topics = listTopics();
    const currentId = getCurrentTopicId();
    const exists = currentId && topics.some((topic) => topic.id === currentId);

    if (exists) {
        return currentId;
    }

    const fallbackId = computeFallbackCurrentTopicId(topics);
    setCurrentTopicId(fallbackId);
    return fallbackId;
}

function getState() {
    const topics = listTopics();
    const currentTopicId = ensureCurrentTopicId();
    return {
        topics,
        currentTopicId,
        currentTopic: topics.find((topic) => topic.id === currentTopicId) || null,
    };
}

module.exports = {
    getState,

    addTopic(text) {
        const trimmed = String(text || '').trim();
        if (!trimmed) {
            throw new Error('Topic text is required');
        }

        const nextOrder = stmts.getMaxSortOrder.get().maxSortOrder + 1;
        const result = stmts.insertTopic.run(trimmed, nextOrder);
        const topic = normalizeTopic(stmts.getTopic.get(result.lastInsertRowid));

        if (!getCurrentTopicId()) {
            setCurrentTopicId(topic.id);
        }

        return topic;
    },

    updateTopic(topicId, text) {
        const trimmed = String(text || '').trim();
        if (!trimmed) {
            throw new Error('Topic text is required');
        }

        stmts.updateTopic.run(trimmed, topicId);
        return normalizeTopic(stmts.getTopic.get(topicId));
    },

    deleteTopic(topicId) {
        const topic = normalizeTopic(stmts.getTopic.get(topicId));
        if (!topic) return null;

        stmts.deleteTopic.run(topicId);
        ensureCurrentTopicId();
        return topic;
    },

    setCurrentTopicId(topicId) {
        const topic = normalizeTopic(stmts.getTopic.get(topicId));
        if (!topic) {
            throw new Error('Topic not found');
        }
        setCurrentTopicId(topic.id);
        return topic;
    },

    stepCurrentTopic(direction) {
        const topics = listTopics();
        if (topics.length === 0) {
            setCurrentTopicId(null);
            return null;
        }

        const activeTopics = topics.filter((topic) => !topic.done);
        const pool = activeTopics.length > 0 ? activeTopics : topics;
        const currentId = ensureCurrentTopicId();
        const currentIndex = pool.findIndex((topic) => topic.id === currentId);
        const safeIndex = currentIndex === -1 ? 0 : currentIndex;
        const delta = direction === 'previous' ? -1 : 1;
        const nextIndex = (safeIndex + delta + pool.length) % pool.length;
        const nextTopic = pool[nextIndex];

        setCurrentTopicId(nextTopic.id);
        return nextTopic;
    },

    markCurrentDone() {
        const currentId = ensureCurrentTopicId();
        if (!currentId) return null;

        stmts.setDone.run(1, currentId);
        const topics = listTopics();
        const nextActive = topics.find((topic) => !topic.done);
        setCurrentTopicId(nextActive ? nextActive.id : topics.find((topic) => topic.id !== currentId)?.id || null);
        return normalizeTopic(stmts.getTopic.get(currentId));
    },

    clearDone() {
        const result = stmts.clearDone.run();
        ensureCurrentTopicId();
        return result.changes;
    },

    stats() {
        const raw = stmts.stats.get();
        return {
            total_topics: raw.total_topics || 0,
            active_topics: raw.active_topics || 0,
            done_topics: raw.done_topics || 0,
            current_topic: getCurrentTopic(),
        };
    },

    recentDone(limit = 20) {
        return stmts.recentDone.all(limit).map(normalizeTopic);
    },
};
