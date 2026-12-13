-- Additive transport staffing fields. Existing legacy driver_name values remain intact.
ALTER TABLE school_staff
    ADD COLUMN IF NOT EXISTS department VARCHAR(100) NULL AFTER job_title;

ALTER TABLE buses
    ADD COLUMN IF NOT EXISTS driver_membership_id INT NULL AFTER driver_name,
    ADD COLUMN IF NOT EXISTS co_driver_membership_id INT NULL AFTER driver_membership_id;

CREATE INDEX IF NOT EXISTS idx_buses_school_driver
    ON buses (school_id, driver_membership_id);
CREATE INDEX IF NOT EXISTS idx_buses_school_co_driver
    ON buses (school_id, co_driver_membership_id);
