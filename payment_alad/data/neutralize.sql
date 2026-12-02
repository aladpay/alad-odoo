-- disable alad payment provider
UPDATE payment_provider
   SET alad_api_key = NULL;
