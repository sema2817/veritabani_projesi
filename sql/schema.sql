create sequence if not exists tickets_id_seq start with 1 increment by 1;

create table users (
    id serial primary key,
    name varchar(120) not null,
    email varchar(160) not null unique,
    password_hash text not null,
    role varchar(20) not null check (role in ('student', 'club_admin'))
);

create table clubs (
    id serial primary key,
    name varchar(140) not null unique,
    description text
);

create table club_members (
    club_id int not null references clubs(id) on delete restrict,
    user_id int not null references users(id) on delete restrict,
    member_role varchar(30) not null check (member_role in ('member', 'admin')),
    primary key (club_id, user_id)
);

create table events (
    id serial primary key,
    club_id int not null references clubs(id) on delete restrict,
    title varchar(160) not null,
    event_date date not null,
    venue varchar(160) not null,
    capacity int not null check (capacity > 0),
    remaining int not null check (remaining >= 0 and remaining <= capacity)
);

create table ticket_types (
    id serial primary key,
    event_id int not null references events(id) on delete restrict,
    name varchar(80) not null,
    price numeric(10, 2) not null check (price >= 0),
    quota int not null check (quota > 0),
    remaining int not null check (remaining >= 0 and remaining <= quota)
);

create table tickets (
    id bigint primary key default nextval('tickets_id_seq'),
    type_id int not null references ticket_types(id) on delete restrict,
    owner_id int not null references users(id) on delete restrict,
    purchased_at timestamp not null default current_timestamp,
    unit_price numeric(10, 2) not null check (unit_price >= 0),
    status varchar(20) not null check (status in ('active', 'cancelled', 'transferred'))
);

create table ticket_transfers (
    id serial primary key,
    ticket_id bigint not null references tickets(id) on delete restrict,
    sender_id int not null references users(id) on delete restrict,
    recipient_id int not null references users(id) on delete restrict,
    transferred_at timestamp not null default current_timestamp,
    check (sender_id <> recipient_id)
);