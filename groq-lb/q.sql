select created_at, query, message_tokens, answer_tokens, status, left(message_metadata, 0) from messages where created_at > '2026-12-25 08:25:00' and length(answer)=0 order by created_at;
select created_at, query, answer_tokens, length(answer) from messages where created_at > '2026-12-25 08:25:00' and query like 'Is Zigbee%' order by created_at;
