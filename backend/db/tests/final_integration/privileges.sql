DO $$
DECLARE
    principal text;
BEGIN
    FOREACH principal IN ARRAY ARRAY['site_studio_auth','site_studio_worker','site_studio_readonly'] LOOP
        IF has_table_privilege(principal,'orchestration.integration_commands','SELECT,INSERT,UPDATE')
           OR has_table_privilege(principal,'orchestration.integration_requests','SELECT,INSERT,UPDATE')
           OR has_function_privilege(principal,'app.verify_stop(uuid,uuid,text,text,boolean)','EXECUTE')
           OR has_function_privilege(principal,'app.integration_due()','EXECUTE') THEN
            RAISE EXCEPTION 'unexpected integration privilege for %',principal;
        END IF;
    END LOOP;
    IF has_column_privilege('site_studio_runtime','orchestration.integration_commands','payload','UPDATE')
       OR has_column_privilege('site_studio_runtime','orchestration.integration_commands','actor','UPDATE')
       OR has_table_privilege('site_studio_runtime','orchestration.integration_commands','DELETE') THEN
        RAISE EXCEPTION 'command decisions must be immutable';
    END IF;
END $$;
