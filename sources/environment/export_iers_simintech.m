% Export IERS transformations for SimInTech. Run: export_iers_simintech
% Each row: t [s], ITRS -> GCRS (9), GCRS -> ITRS (9).
% Matrix entries are written row by row: C11 C12 C13 C21 ... C33.

project_dir = fileparts(mfilename('fullpath'));
addpath(project_dir, '-begin');

epoch_utc = [2025, 1, 1, 0, 0, 0];
duration_s = 5680;
step_s = 1;
sample_times = unique([0:step_s:duration_s, duration_s]);

eop = read_eop(fullfile(project_dir, 'finals2000A.all'));
table_data = zeros(numel(sample_times), 19);
epoch_day = datenum(epoch_utc(1:3));
epoch_seconds = epoch_utc(4)*3600 + epoch_utc(5)*60 + epoch_utc(6);

for row = 1:numel(sample_times)
    t = sample_times(row);
    elapsed = epoch_seconds + t;
    calendar = datevec(epoch_day + floor(elapsed/86400));
    seconds_of_day = mod(elapsed, 86400);
    utc = [calendar(1:3), floor(seconds_of_day/3600), ...
           floor(mod(seconds_of_day, 3600)/60), mod(seconds_of_day, 60)];

    frames = earth_frames(utc, eop);
    C_I_from_E = frames.C_I_from_E;
    C_E_from_I = frames.C_E_from_I;
    assert(norm(C_I_from_E*C_E_from_I - eye(3), 'fro') < 1e-10);
    assert(abs(det(C_I_from_E) - 1) < 1e-10);

    table_data(row,:) = [t, reshape(C_I_from_E.', 1, 9), ...
                            reshape(C_E_from_I.', 1, 9)];
end

output_file = fullfile(project_dir, 'iers_matrices_for_simintech.txt');
fid = fopen(output_file, 'wt');
if fid < 0
    error('Cannot write %s', output_file);
end
unwind_protect
    row_format = ['%.6f', repmat(' %.16g', 1, 18), '\n'];
    fprintf(fid, row_format, table_data.');
unwind_protect_cleanup
    close_status = fclose(fid);
end_unwind_protect
if close_status ~= 0
    error('Could not close %s after writing', output_file);
end

fprintf('Saved %d rows to %s\n', rows(table_data), output_file);
