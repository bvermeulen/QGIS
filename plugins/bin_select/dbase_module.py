import time
import sqlite3
import pandas as pd
from sqlalchemy import create_engine, text, bindparam


def progress_message_generator(message: str):
    print()
    loop_dash = ["\u2014", "\\", "|", "/"]
    i = 1
    print_interval = 1
    while True:
        print(f"\r{loop_dash[int(i/print_interval) % 4]} {i} {message}", end="")
        i += 1
        yield


db_tables = {
    "seis_config": "seis_config",
    "sps_rcv": "sps_rcv",
    "sps_src": "sps_src",
    "sps_x": "sps_x",
    "traces": "traces",
}


class DbConnect:
    def __init__(self, func):
        self.func = func

    def __get__(self, instance, _):
        if instance is None:
            return self

        def inner(*args, **kwargs):
            result = None
            try:
                connection = sqlite3.connect(instance.database_file)
                connection.enable_load_extension(True)
                connection.execute('SELECT load_extension("mod_spatialite")')
                cursor = connection.cursor()
                result = self.func(instance, *args, cursor, **kwargs)
                connection.commit()

            except sqlite3.Error as error:
                print(
                    f"Error while connect to sqlite {instance.database_file}: {error}"
                )

            finally:
                if connection:
                    cursor.close()
                    connection.close()

            return result

        return inner


class DbGeneral:
    def __init__(self, database_file):
        self.database_file = database_file
        self.config_table = db_tables["seis_config"]
        self.rcv_table = db_tables["sps_rcv"]
        self.src_table = db_tables["sps_src"]
        self.x_table = db_tables["sps_x"]
        self.traces_table = db_tables["traces"]
        self._engine = create_engine("".join(["sqlite:///", str(database_file)]))

    @property
    def engine(self):
        return self._engine

    @DbConnect
    def get_config_from_db(self, cursor):
        sql_string = f"select value from {self.config_table} WHERE key = ?;"

        config = {}
        config["file_stem"] = cursor.execute(sql_string, ("file_stem",)).fetchone()[0]
        config["azimuth"] = float(
            cursor.execute(sql_string, ("azimuth",)).fetchone()[0]
        )
        config["bin_easting_orig"] = float(
            cursor.execute(sql_string, ("bin_easting_orig",)).fetchone()[0]
        )
        config["bin_northing_orig"] = float(
            cursor.execute(sql_string, ("bin_northing_orig",)).fetchone()[0]
        )
        config["bin_sp_int"] = float(
            cursor.execute(sql_string, ("bin_sp_int",)).fetchone()[0]
        )
        config["bin_rp_int"] = float(
            cursor.execute(sql_string, ("bin_rp_int",)).fetchone()[0]
        )
        config["bin_nb_sp"] = int(
            float(cursor.execute(sql_string, ("bin_nb_sp",)).fetchone()[0])
        )
        config["bin_nb_rp"] = int(
            float(cursor.execute(sql_string, ("bin_nb_rp",)).fetchone()[0])
        )
        config["rcv_easting_orig"] = float(
            float(cursor.execute(sql_string, ("rcv_easting_orig",)).fetchone()[0])
        )
        config["rcv_northing_orig"] = float(
            float(cursor.execute(sql_string, ("rcv_northing_orig",)).fetchone()[0])
        )
        config["rcv_line_orig"] = int(
            float(cursor.execute(sql_string, ("rcv_line_orig",)).fetchone()[0])
        )
        config["rcv_point_orig"] = int(
            float(cursor.execute(sql_string, ("rcv_point_orig",)).fetchone()[0])
        )
        config["rl_int"] = float(
            float(cursor.execute(sql_string, ("rl_int",)).fetchone()[0])
        )
        config["rp_int"] = float(
            float(cursor.execute(sql_string, ("rp_int",)).fetchone()[0])
        )
        config["src_easting_orig"] = float(
            float(cursor.execute(sql_string, ("src_easting_orig",)).fetchone()[0])
        )
        config["src_northing_orig"] = float(
            float(cursor.execute(sql_string, ("src_northing_orig",)).fetchone()[0])
        )
        config["src_line_orig"] = int(
            float(cursor.execute(sql_string, ("src_line_orig",)).fetchone()[0])
        )
        config["src_point_orig"] = int(
            float(cursor.execute(sql_string, ("src_point_orig",)).fetchone()[0])
        )
        config["sl_int"] = float(
            float(cursor.execute(sql_string, ("sl_int",)).fetchone()[0])
        )
        config["sp_int"] = float(
            float(cursor.execute(sql_string, ("sp_int",)).fetchone()[0])
        )
        config["epsg"] = int(float(cursor.execute(sql_string, ("epsg",)).fetchone()[0]))
        config["offset_range"] = [
            int(v)
            for v in cursor.execute(sql_string, ("offset_range",))
            .fetchone()[0]
            .split(",")
        ]
        config["offset"] = float(cursor.execute(sql_string, ("offset",)).fetchone()[0])
        config["src_indexes"] = [
            int(v)
            for v in cursor.execute(sql_string, ("src_indexes",))
            .fetchone()[0]
            .split(",")
        ]
        return config

    @DbConnect
    def update_seis_config(self, key, value, cursor):
        sql_string = (
            f"INSERT OR REPLACE INTO {self.config_table} (key, value) "
            f"VALUES (?, ?);"
        )
        cursor.execute(sql_string, (key, value))

    @DbConnect
    def delete_rows(self, table, cursor):
        sql_string = f"DELETE FROM {table};"
        cursor.executescript(sql_string)

    def read_sps_df(self, type: str):
        match type.lower():
            case "rcv":
                table = self.rcv_table
            case "src":
                table = self.src_table
            case "x":
                table = self.x_table
            case _:
                assert False, "wrong type of SPS table"

        return pd.read_sql_table(table, con=self._engine)

    def store_traces_df(self, df):
        self.delete_rows(self.traces_table)
        df.to_sql(
            name=self.traces_table, con=self.engine, if_exists="replace", index=False
        )

    def get_bin(
        self, bin_src: int, bin_rcv: int, src_indexes, max_offset
    ) -> pd.DataFrame:
        query = text(
            f"SELECT * FROM {self.traces_table} WHERE "
            f"bin_sp = :bin_sp AND bin_rp = :bin_rp AND "
            f"src_index in :src_indexes AND offset < :max_offset;"
        )
        query = query.bindparams(bindparam("src_indexes", expanding=True))
        bin_df = pd.read_sql(
            query,
            con=self.engine,
            params={
                "bin_sp": bin_src,
                "bin_rp": bin_rcv,
                "src_indexes": src_indexes,
                "max_offset": max_offset,
            },
        )
        return bin_df

    @DbConnect
    def clear_bins(self, cursor):
        sql_string = (
            "UPDATE bins SET "
            "bin_count = null, "
            "offset = null, "
            "src_indexes = null;"
        )
        cursor.execute(sql_string)

    @DbConnect
    def bin_traces(self, offset, indexes, cursor):
        sql_string = (
            f"UPDATE bins SET "
            f"offset = new_offset, "
            f"bin_count = new_bin_count, "
            f"src_indexes = new_src_indexes "
            f"FROM (SELECT "
            f"bin_id, "
            f"offset as new_offset, "
            f"sum(bin_count) as new_bin_count, "
            f"group_concat(src_index, ', ') as new_src_indexes "
            f"FROM bins_offset boffs NOT INDEXED "
            f"WHERE "
            f"boffs.offset = ? AND "
            f"boffs.src_index IN ({", ".join("?" for _ in indexes)}) AND "
            f"boffs.bin_count IS NOT NULL "
            f"GROUP BY boffs.bin_id, boffs.offset "
            f") AS boffs_grouped "
            f"WHERE bins.bin_id = boffs_grouped.bin_id;"
        )
        cursor.execute(sql_string, (offset, *indexes))

    @DbConnect
    def set_index_traces(self, cursor):
        sql_string = "DROP INDEX IF EXISTS bin_idx"
        cursor.execute(sql_string)

        sql_string = f"CREATE INDEX bin_idx ON {self.traces_table} (bin_sp, bin_rp);"
        cursor.execute(sql_string)
