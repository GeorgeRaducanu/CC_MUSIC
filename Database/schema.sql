CREATE TABLE authors (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE folders (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE songs (
    id SERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    source_url TEXT NULL
);

CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL CHECK(role IN ('admin', 'user'))
);

CREATE TABLE user_folders (
    user_id INTEGER NOT NULL,
    folder_id INTEGER NOT NULL,
    PRIMARY KEY (user_id, folder_id),
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY(folder_id) REFERENCES folders(id) ON DELETE CASCADE
);

CREATE TABLE folder_songs (
    folder_id INTEGER NOT NULL,
    song_id INTEGER NOT NULL,
    PRIMARY KEY (folder_id, song_id),
    FOREIGN KEY(folder_id) REFERENCES folders(id) ON DELETE CASCADE,
    FOREIGN KEY(song_id) REFERENCES songs(id) ON DELETE CASCADE
);

CREATE TABLE song_authors (
    song_id INTEGER NOT NULL,
    author_id INTEGER NOT NULL,
    PRIMARY KEY (song_id, author_id),
    FOREIGN KEY(song_id) REFERENCES songs(id),
    FOREIGN KEY(author_id) REFERENCES authors(id)
);

CREATE TABLE song_ratings(
    song_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 10),
    PRIMARY KEY (song_id, user_id),
    FOREIGN KEY(song_id) REFERENCES songs(id) ON DELETE CASCADE,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE search_queries (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    query_text TEXT NOT NULL CHECK (length(trim(query_text)) > 0),
    timestamp TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX search_queries_user_timestamp_idx
    ON search_queries (user_id, timestamp DESC);

CREATE TABLE playback_events (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    song_id INTEGER NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX playback_events_user_timestamp_idx
    ON playback_events (user_id, timestamp DESC);

-- Default data insertion for testing
INSERT INTO "users" ("username", "password", "email", "role") VALUES
('au',	'au',	'au@gmail.com',	'user'),
('of',	'of',	'of@example.com',	'admin');

INSERT INTO "authors" ("name") VALUES
('ABBA'),
('Beyonce'),
('LadyGaga'),
('Queen'),
('Michael Jackson'),
('The Beatles'),
('Adele'),
('Ed Sheeran'),
('Dua Lipa'),
('Coldplay'),
('Eminem'),
('Rihanna'),
('Bruno Mars'),
('Taylor Swift'),
('The Weeknd'),
('Billie Eilish'),
('Linkin Park'),
('Mark Ronson'),
('Bradley Cooper'),
('Jay-Z'),
('Colby O''Donis'),
('Dido');

-- tre si favorite si asculta mai tarziu (2 cu 2)
INSERT INTO "folders" ("name") VALUES
('folder_1'),
('folder_2'),
('Disco party'),
('Disco party 2'),
('Ireland''s top 40'),
('Italy''s top 40'),
('Nicaragua''s top 40'),
('Bulgaria''s top 40'),
('Romania''s top 40'),
('Favourites'),
('Listen Later'),
('Favourites'),
('Listen Later');

INSERT INTO "songs" ("title", "source_url") VALUES
('Dancing Queen',	'https://youtu.be/xFrGuyw1V8s?si=jQjZkLKTI78WP18N'),
('Mamma Mia',	'https://youtu.be/unfzfe8f9NI?si=LWCi2kUXBCASXaQx'),
('Waterloo',	'https://youtu.be/Sj_9CiNkkn4'),
('Gimme! Gimme! Gimme! (A Man After Midnight)',	'https://youtu.be/XEjLoHdbVeE'),
('Take a Chance on Me',	'https://youtu.be/-crgQGdpZR0'),
('Halo',	'https://youtu.be/bnVUHWCynig'),
('Crazy In Love',	'https://youtu.be/ViwtNLUqkMY'),
('Single Ladies (Put a Ring on It)',	'https://youtu.be/4m1EFMoRFvY'),
('Poker Face',	'https://youtu.be/bESGLojNYSo'),
('Bad Romance',	'https://youtu.be/qrO4YZeyl0I'),
('Just Dance',	'https://youtu.be/2Abk1jAONjw'),
('Shallow',	'https://youtu.be/bo_efYhYU2A'),
('Bohemian Rhapsody',	'https://youtu.be/fJ9rUzIMcZQ'),
('Don''t Stop Me Now',	'https://youtu.be/HgzGwKwLmgM'),
('Billie Jean',	'https://youtu.be/Zi_XLOBDo_Y'),
('Thriller',	'https://youtu.be/sOnqjkJTMaA'),
('Hey Jude',	'https://youtu.be/A_MjCqQoLLA'),
('Let It Be',	'https://youtu.be/QDYfEBY9NM4'),
('Hello',	'https://youtu.be/YQHsXMglC9A'),
('Rolling in the Deep',	'https://youtu.be/rYEDA3JcQqw'),
('Shape of You',	'https://youtu.be/JGwWNGJdvx8'),
('Perfect',	'https://youtu.be/2Vv-BfVoq4g'),
('Levitating',	'https://youtu.be/TUVcZfQe-Kw'),
('Don''t Start Now',	'https://youtu.be/oygrmJFKYZY'),
('Yellow',	'https://youtu.be/yKNxeF4KMsY'),
('Viva La Vida',	'https://youtu.be/dvgZkm1xWPE'),
('Lose Yourself',	'https://youtu.be/_Yhyp-_hX2s'),
('Stan',	'https://youtu.be/gOMhN-hfMtY'),
('Umbrella',	'https://youtu.be/CvBfHwUxHIk'),
('Uptown Funk',	'https://youtu.be/OPf0YbXqDm0'),
('Just the Way You Are',	'https://youtu.be/LjhCEhWiKXk'),
('Shake It Off',	'https://youtu.be/nfWlot6h_JM'),
('Blank Space',	'https://youtu.be/e-ORhEE9VVg'),
('Blinding Lights',	'https://youtu.be/4NRXx6U8ABQ'),
('Save Your Tears',	'https://youtu.be/XXYlFuWEuKI'),
('bad guy',	'https://youtu.be/DyDfgMOUjCI'),
('In the End',	'https://youtu.be/eVTXPUF4Oz4');

INSERT INTO "folder_songs" ("folder_id", "song_id") VALUES
(1,	1),
(1,	2),
(1,	3),
(1,	5),
(1,	6),
(1,	7),
(1,	8),
(1,	13),
(1,	19),
(1,	20),
(1,	21),
(1,	32),
(2,	9),
(2,	10),
(2,	12),
(2,	23),
(2,	24),
(2,	29),
(3,	4),
(3,	14),
(3,	30),
(3,	34),
(4,	10),
(4,	11),
(4,	30),
(4,	34),
(5,	21),
(5,	22),
(5,	24),
(5,	32),
(5,	35),
(6,	23),
(6,	30),
(6,	32),
(6,	34),
(7,	1),
(7,	2),
(7,	24),
(7,	30),
(7,	34),
(7,	35),
(8,	1),
(8,	2),
(8,	21),
(8,	32),
(8,	34),
(8,	36),
(9,	2),
(9,	23),
(9,	24),
(9,	30),
(9,	33),
(10,	13),
(10,	17),
(10,	18),
(10,	19),
(10,	25),
(10,	27),
(10,	37),
(11,	13),
(11,	15),
(11,	28),
(11,	36),
(12,	30),
(12,	34),
(12,	35),
(13,	16),
(13,	26),
(13,	31);

INSERT INTO "song_authors" ("song_id", "author_id") VALUES
(1,	1),
(2,	1),
(3,	1),
(4,	1),
(5,	1),
(6,	2),
(7,	2),
(7,	20),
(8,	2),
(9,	3),
(10,	3),
(11,	3),
(11,	21),
(12,	3),
(12,	19),
(13,	4),
(14,	4),
(15,	5),
(16,	5),
(17,	6),
(18,	6),
(19,	7),
(20,	7),
(21,	8),
(22,	8),
(23,	9),
(24,	9),
(25,	10),
(26,	10),
(27,	11),
(28,	11),
(28,	22),
(29,	12),
(29,	20),
(30,	18),
(30,	13),
(31,	13),
(32,	14),
(33,	14),
(34,	15),
(35,	15),
(36,	16),
(37,	17);

INSERT INTO "user_folders" ("user_id", "folder_id") VALUES
(1,	1),
(1,	2),
(1,	3),
(1,	5),
(1,	6),
(1,	7),
(1,	8),
(1,	9),
(1, 10),
(1, 11),
(2,	4),
(2,	5),
(2,	6),
(2,	7),
(2,	8),
(2,	9),
(2, 12),
(2, 13);

INSERT INTO song_ratings (song_id, user_id, rating) VALUES
(1, 1, 8),
(2, 1, 9),
(2, 2, 7);
