update provider_model_credentials set encrypted_config = jsonb_set(encrypted_config::jsonb, '{endpoint_url}', '"http://172.18.0.1:8787/v1"')::text, updated_at=now() where model_name='openai/gpt-oss-120b' and model_type='llm';
select model_name, model_type, encrypted_config::jsonb->>'endpoint_url' from provider_model_credentials;
