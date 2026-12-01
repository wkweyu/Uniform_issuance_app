-- Backfill only legacy staff whose school and role are explicit in staffdepts,
-- and who are not marked as transferred. Existing identities and memberships
-- are never updated or deleted. A same-school login is linked only when its
-- StaffID is an exact, unique match and it is not already linked.
INSERT INTO `school_staff` (
    `school_id`, `staff_id`, `user_id`, `status`, `job_title`, `department`,
    `is_teacher`, `start_date`, `created_by`, `updated_by`
)
SELECT
    d.`school_id`,
    s.`staffID`,
    CASE
        WHEN matched_user.`user_id` IS NOT NULL
         AND NOT EXISTS (
             SELECT 1
             FROM `school_staff` linked_user
             WHERE linked_user.`school_id` = d.`school_id`
               AND linked_user.`user_id` = matched_user.`user_id`
         )
        THEN matched_user.`user_id`
        ELSE NULL
    END,
    'active',
    NULL,
    TRIM(d.`dept`),
    CASE WHEN LOWER(TRIM(d.`dept`)) = 'teacher' THEN 1 ELSE 0 END,
    NULL,
    NULL,
    NULL
FROM `staff` s
JOIN `staffdepts` d ON d.`deptID` = s.`deptID`
LEFT JOIN (
    SELECT
        u.`school_id`,
        BINARY u.`StaffID` AS `staff_id_binary`,
        MIN(u.`userNo`) AS `user_id`
    FROM `users` u
    WHERE u.`StaffID` IS NOT NULL
      AND TRIM(u.`StaffID`) <> ''
    GROUP BY u.`school_id`, BINARY u.`StaffID`
    HAVING COUNT(*) = 1
) matched_user
  ON matched_user.`school_id` = d.`school_id`
 AND matched_user.`staff_id_binary` = BINARY s.`staffID`
WHERE LOWER(TRIM(d.`dept`)) IN ('teacher', 'support')
  AND UPPER(TRIM(s.`transfered`)) = 'NO'
  AND NOT EXISTS (
      SELECT 1
      FROM `school_staff` existing_membership
      WHERE existing_membership.`school_id` = d.`school_id`
        AND BINARY existing_membership.`staff_id` = BINARY s.`staffID`
  );
