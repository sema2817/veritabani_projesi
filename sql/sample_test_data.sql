-- Fresh schema only. Install tickets.sql first.
BEGIN;
insert into users (name, email, password_hash, role) values
('admin ytu', 'admin1@clubhub.local', 'demo_hash_1', 'club_admin'),
('baskan ytu', 'admin2@clubhub.local', 'demo_hash_2', 'club_admin'),
('koordinator', 'admin3@clubhub.local', 'demo_hash_3', 'club_admin'),
('ogrenci 1', 'stu1@clubhub.local', 'demo_hash_4', 'student'),
('ogrenci 2', 'stu2@clubhub.local', 'demo_hash_5', 'student'),
('ogrenci 3', 'stu3@clubhub.local', 'demo_hash_6', 'student'),
('ogrenci 4', 'stu4@clubhub.local', 'demo_hash_7', 'student'),
('ogrenci 5', 'stu5@clubhub.local', 'demo_hash_8', 'student'),
('ogrenci 6', 'stu6@clubhub.local', 'demo_hash_9', 'student'),
('ogrenci 7', 'stu7@clubhub.local', 'demo_hash_10', 'student');

insert into clubs (name, description) values
('yoda iha', 'insansiz hava araci yazilim ekibi'),
('uask', 'otonom sistemler ve roket toplulugu'),
('cansasligi', 'saglik ve farkindalik kulubu'),
('bilgisayar kulubu', 'yazilim ve algoritma etkinlikleri'),
('robotik kulubu', 'gomulu sistemler ve mekanik'),
('yapay zeka kulubu', 'makine ogrenmesi atolyeleri'),
('girisimcilik kulubu', 'fikirden urune bulusmalari'),
('tasarim kulubu', 'ui ux ve endustriyel tasarim'),
('fotoğraf kulubu', 'kampus cekim gezileri'),
('satranc kulubu', 'turnuvalar ve analiz');

insert into club_members (club_id, user_id, member_role) values
(1, 1, 'admin'),
(2, 2, 'admin'),
(3, 3, 'admin'),
(1, 4, 'member'),
(2, 5, 'member'),
(3, 6, 'member'),
(4, 7, 'member'),
(5, 8, 'member'),
(6, 9, 'member'),
(7, 10, 'member');

insert into events (club_id, title, event_date, venue, capacity, remaining) values
(1, 'iha telemetri atolyesi', CURRENT_DATE + 47, 'davutpasa a blok', 60, 60),
(2, 'roket yakit semineri', CURRENT_DATE + 51, 'besiktas konferans', 80, 80),
(3, 'saglikli yasam soylesi', CURRENT_DATE + 55, 'davutpasa salon 2', 50, 50),
(4, 'algoritma kampi', CURRENT_DATE + 57, 'lab 101', 40, 40),
(5, 'stm32 giris', CURRENT_DATE + 59, 'gomulu lab', 35, 35),
(6, 'makine ogrenmesi 101', CURRENT_DATE + 62, 'amfi b', 90, 90),
(7, 'girisimci bulusmasi', CURRENT_DATE + 64, 'kuluçka merkezi', 45, 45),
(8, 'arayuz tasarimi', CURRENT_DATE + 67, 'tasarim studyosu', 30, 30),
(9, 'kampus fotografi', CURRENT_DATE + 70, 'bahce alani', 25, 25),
(10, 'bahar satranc turnuvasi', CURRENT_DATE + 73, 'ogrenci merkezi', 32, 32);

insert into ticket_types (event_id, name, price, quota, remaining) values
(1, 'standart', 50.00, 40, 40),
(1, 'vip', 120.00, 20, 20),
(2, 'standart', 60.00, 60, 60),
(2, 'ogrenci', 30.00, 20, 20),
(3, 'standart', 0.00, 50, 50),
(4, 'standart', 75.00, 40, 40),
(5, 'standart', 90.00, 35, 35),
(6, 'standart', 40.00, 70, 70),
(7, 'standart', 25.00, 45, 45),
(8, 'standart', 55.00, 30, 30);

insert into tickets (type_id, owner_id, unit_price, status) values
(1, 4, 50.00, 'active'),
(1, 5, 50.00, 'active'),
(2, 6, 120.00, 'active'),
(3, 7, 60.00, 'active'),
(4, 8, 30.00, 'active'),
(5, 9, 0.00, 'active'),
(6, 10, 75.00, 'active'),
(7, 4, 90.00, 'active'),
(8, 5, 40.00, 'active'),
(9, 6, 25.00, 'active');

UPDATE tickets SET status = 'cancelled' WHERE id = 5;

SELECT transfer_ticket(7, 10, 4);
SELECT transfer_ticket(1, 4, 5);
SELECT transfer_ticket(2, 5, 6);
SELECT transfer_ticket(3, 6, 7);
SELECT transfer_ticket(4, 7, 8);
SELECT transfer_ticket(6, 9, 10);
SELECT transfer_ticket(8, 4, 9);
SELECT transfer_ticket(9, 5, 8);
SELECT transfer_ticket(10, 6, 7);
SELECT transfer_ticket(1, 5, 9);
COMMIT;
