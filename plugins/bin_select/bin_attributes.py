from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib as mpl
import matplotlib.pyplot as plt
import matplotlib.colors as colors
import matplotlib.ticker as ticker
from matplotlib.projections import register_projection
from windrose import WindroseAxes
from .dbase_module import DbGeneral

DEG2RAD = np.pi / 180.0
PLOT_BINS_WIDTH = 1 / 5
NSECTORS = 16
OFFSET_MARGIN = 1.2
BASE_FONTSIZE = 10
FIGSIZE = (8, 8)
MIN_TEXT = 4
LEGEND_BOTTOM_SPACE = 0.20
LEGEND_X = -0.1
LEGEND_Y = -0.60
LEGEND_VISIBLE_SCALE = 0.63

register_projection(WindroseAxes)


class BinCalcs:

    def __init__(self, config: dict):
        bin_origin = (
            config["bin_easting_orig"],
            config["bin_northing_orig"],
            config["azimuth"] * DEG2RAD,
        )
        self.bin_src_int = config["bin_sp_int"]
        self.bin_rcv_int = config["bin_rp_int"]
        self.bin_x_o = bin_origin[0]
        self.bin_y_o = bin_origin[1]
        self.cos_azim = np.cos(bin_origin[2])
        self.sin_azim = np.sin(bin_origin[2])
        self.cos_azim_ccw = np.cos(-bin_origin[2])
        self.sin_azim_ccw = np.sin(-bin_origin[2])

        self.rcv_x_o = config["rcv_easting_orig"]
        self.rcv_y_o = config["rcv_northing_orig"]
        self.rcv_line_o = config["rcv_line_orig"]
        self.rcv_point_o = config["rcv_point_orig"]
        self.rl_int = config["rl_int"]
        self.rp_int = config["rp_int"]
        self.src_x_o = config["src_easting_orig"]
        self.src_y_o = config["src_northing_orig"]
        self.src_line_o = config["src_line_orig"]
        self.src_point_o = config["src_point_orig"]
        self.sl_int = config["sl_int"]
        self.sp_int = config["sp_int"]

    def xy_rotation_clockwise(self, x: float, y: float) -> tuple[float, float]:
        x_trans = x * self.cos_azim + y * self.sin_azim
        y_trans = -x * self.sin_azim + y * self.cos_azim
        return x_trans, y_trans

    def xy_rotation_ccw(self, x: float, y: float) -> tuple[float, float]:
        x_trans = x * self.cos_azim_ccw + y * self.sin_azim_ccw
        y_trans = -x * self.sin_azim_ccw + y * self.cos_azim_ccw
        return x_trans, y_trans

    def calc_bin_on_dist(
        self, src_distance: float, rcv_distance: float
    ) -> tuple[float, float]:
        x, y = self.xy_rotation_clockwise(src_distance, rcv_distance)
        x += self.bin_x_o
        y += self.bin_y_o
        return x, y

    def calc_bin_xy(self, bin_sp: int, bin_rp: int) -> tuple[float, float]:
        src_distance = bin_sp * self.bin_src_int
        rcv_distance = bin_rp * self.bin_rcv_int
        x, y = self.calc_bin_on_dist(src_distance, rcv_distance)
        return x, y

    def calc_bin_gridpoint(self, x: float, y: float) -> tuple[int, int]:
        x -= self.bin_x_o
        y -= self.bin_y_o
        x, y = self.xy_rotation_ccw(x, y)
        index_sp = round(x / self.bin_src_int)  # replace with round if it does not work
        index_rp = round(y / self.bin_rcv_int)
        return index_sp, index_rp

    def calc_rcv_xy(self, line: int, point: int) -> tuple[float, float]:
        # receiver lines are oriented along the north (y) axis
        x = np.sign(self.sp_int) * (line - self.rcv_line_o) * self.rp_int
        y = (point - self.rcv_point_o) * self.rp_int
        x_trans, y_trans = self.xy_rotation_clockwise(x, y)
        easting = x_trans + self.rcv_x_o
        northing = y_trans + self.rcv_y_o
        return easting, northing

    def calc_src_xy(self, line: int, point: int) -> tuple[float, float]:
        # source lines are oriented along the east (x) axis
        x = np.sign(self.sp_int) * (point - self.src_point_o) * self.rp_int
        y = (line - self.src_line_o) * self.rp_int
        x_trans, y_trans = self.xy_rotation_clockwise(x, y)
        easting = x_trans + self.src_x_o
        northing = y_trans + self.src_y_o
        return easting, northing

    def calc_rcv_gridpoint(self, easting: float, northing: float) -> tuple[int, int]:
        x = easting - self.rcv_x_o
        y = northing - self.rcv_y_o
        x_trans, y_trans = self.xy_rotation_ccw(x, y)
        line = round(x_trans / self.sp_int + self.rcv_line_o)
        point = round(y_trans / self.rp_int + self.rcv_point_o)
        return line, point

    def calc_src_gridpoint(self, easting: float, northing: float) -> tuple[int, int]:
        x = easting - self.src_x_o
        y = northing - self.src_y_o
        x_trans, y_trans = self.xy_rotation_ccw(x, y)
        line = round(y_trans / self.rp_int + self.src_line_o)
        point = round(x_trans / self.sp_int + self.src_point_o)
        return line, point

    def calc_bin_sp_extent(
        self, easting: float, northing: float, offset: float
    ) -> tuple[int, int, int, int]:
        a, b = self.calc_src_gridpoint(easting, northing)
        x_trans, y_trans = self.xy_rotation_clockwise(offset, offset)
        src_x_min = min(easting - x_trans, easting + x_trans)
        src_x_max = max(easting - x_trans, easting + x_trans)
        src_y_min = min(northing - y_trans, northing + y_trans)
        src_y_max = max(northing - y_trans, northing + y_trans)
        line_1, point_1 = self.calc_src_gridpoint(src_x_min, src_y_min)
        line_2, point_2 = self.calc_src_gridpoint(src_x_max, src_y_max)
        return (
            min(line_1, line_2),
            max(line_1, line_2),
            min(point_1, point_2),
            max(point_1, point_2),
        )


class BinAttributes:

    def __init__(
        self, db_file: Path, center_bin: tuple[int, int], offset, src_indexes
    ) -> pd.DataFrame:
        self.db = DbGeneral(db_file)
        self.center_bin = center_bin
        self.offset = offset
        self.src_indexes = src_indexes

    def get_surrounding_bins(self) -> np.array:
        bins_df = np.empty((3, 3), dtype=object)
        for i in [-1, 0, 1]:
            for j in [-1, 0, 1]:
                selector = np.array([i, j], dtype=int)
                bin = (self.center_bin + selector).tolist()
                bins_df[i, j] = self.db.get_bin(
                    bin[0], bin[1], self.src_indexes, self.offset
                )
        return bins_df


class Plot:
    def __init__(self, bins_df: np.array):
        self.bins_df = bins_df
        self.legend = None
        self.fig = None
        self.axes = None

    def setup_plot_cartesian(self, figsize: tuple[int, int]) -> None:
        self.fig, self.axes = plt.subplots(
            3, 3, sharex=True, sharey=True, figsize=figsize
        )
        self.fig.canvas.mpl_connect("resize_event", self.on_resize)
        self.fig.tight_layout(pad=1.2)
        self.fig.subplots_adjust(wspace=0, hspace=0)
        labelsize = BASE_FONTSIZE
        for i, ax in enumerate(self.axes.flat):
            ax.tick_params(axis="both", labelsize=labelsize)
            if i == 6:
                ax.tick_params(left=True, bottom=True)
                ax.label_outer()
            else:
                ax.tick_params(left=False, bottom=False)
                ax.tick_params(labelleft=False, labelbottom=False)

        ax.xaxis.set_major_locator(ticker.MaxNLocator(5))
        ax.yaxis.set_major_locator(ticker.MaxNLocator(5))
        self.set_text_label_sizes()

    def setup_plot_polar(self, figsize: tuple[int, int]) -> None:
        self.fig, axes_cartesian = plt.subplots(
            3, 3, sharex=True, sharey=True, figsize=figsize
        )
        self.fig.canvas.mpl_connect("resize_event", self.on_resize)
        axes = []
        self.fig.subplots_adjust(wspace=0.0, hspace=0.0)
        self.fig.tight_layout(pad=0)
        legend_space = (
            LEGEND_BOTTOM_SPACE if self.get_scale() > LEGEND_VISIBLE_SCALE else 0
        )
        self.fig.subplots_adjust(bottom=legend_space)

        for axc in axes_cartesian.flat:
            axc.tick_params(
                left=False, bottom=False, labelleft=False, labelbottom=False
            )
            axc.set_aspect("equal")
            ax = self.fig.add_axes(
                axc.get_position(),
                projection="windrose",
                frameon=False,
            )
            ax.tick_params(left=False, bottom=False, labelleft=False, labelbottom=False)
            axes.append(ax)

        self.axes = np.array(axes).reshape(3, 3)

        self.set_text_label_sizes()
        self.set_legend()

    def get_scale(self) -> float:
        if self.fig is None:
            return 1.0

        width, height = self.fig.get_size_inches()
        return min(width / FIGSIZE[0], height / FIGSIZE[1])

    def set_text_label_sizes(self) -> None:
        scale = self.get_scale()
        size = max(MIN_TEXT, scale * BASE_FONTSIZE)
        for i, ax in enumerate(np.array(self.axes).flat):
            for t in ax.texts:
                t.set_fontsize(size)
            if i == 6:
                ax.tick_params(axis="both", labelsize=size)

        if self.legend:
            for text in self.legend.get_texts():
                text.set_fontsize(size)

    def set_legend(self) -> None:
        if not self.legend:
            return

        if (scale := self.get_scale()) > LEGEND_VISIBLE_SCALE:
            self.legend.set_visible(True)
            self.legend.set_bbox_to_anchor((LEGEND_X, LEGEND_Y / scale))

        else:
            self.legend.set_visible(False)

    def on_resize(self, event=None) -> None:
        self.set_text_label_sizes()
        self.set_legend()
        self.fig.canvas.draw_idle()

    def plot_diagram(self, plot_fn) -> mpl.figure.Figure:
        for i in [-1, 0, 1]:
            for j in [-1, 0, 1]:
                plot_fn(i, j)

        self.on_resize()
        return self.fig

    @staticmethod
    def plot():
        plt.show()

    def calc_bin_values(self, i: int, j: int) -> tuple[int, int, int, float, float]:
        bin_df = self.bins_df[i, j]
        bin_traces = len(bin_df)
        try:
            src_midline = int(np.mean((bin_df.src_line + bin_df.rcv_point)) * 0.5)
            src_midpoint = int(np.mean((bin_df.src_point + bin_df.rcv_line)) * 0.5)
            easting = bin_df.mid_point_x.mean()
            northing = bin_df.mid_point_y.mean()
        except ValueError:
            src_midline = 0
            src_midpoint = 0
            easting = 0.0
            northing = 0.0

        return src_midline, src_midpoint, easting, northing, bin_traces


class PlotOffset(Plot):
    def __init__(self, bins_df: np.array, fig_size: tuple[int, int]):
        super().__init__(bins_df)
        self.setup_plot_cartesian(fig_size)

    def __del__(self):
        """destructor to remove all figures as otherwise they accumulate in memory"""
        plt.close("all")

    def plot_offset(self, i: int, j: int) -> None:
        bin_df = self.bins_df[i, j]
        if bin_df.empty:
            return
        src_midline, src_midpoint, *_ = self.calc_bin_values(i, j)
        bin_text = f"{src_midline}\n" f"{src_midpoint}"
        offsets = sorted(list(bin_df.offset))
        traces = np.arange(1, len(offsets) + 1, 1)
        self.axes[1 + i, 1 + j].bar(traces, offsets)
        self.axes[1 + i, 1 + j].text(
            0.02 * traces[-1],
            0.88 * offsets[-1],
            bin_text,
            size=BASE_FONTSIZE,
            color="red",
        )

    def diagram(self):
        return self.plot_diagram(self.plot_offset)


class PlotSpider(Plot):

    def __init__(self, bins_df: np.array, offset: float, figsize: tuple[int, int]):
        super().__init__(bins_df)
        self.offset = offset
        self.setup_plot_cartesian(figsize)

    def __del__(self):
        """destructor to remove all figures as otherwise they accumulate in memory"""
        plt.close("all")

    def plot_spider(self, i: int, j: int) -> None:
        bin_df = self.bins_df[i, j]
        if bin_df.empty:
            return
        max_offset = self.offset
        src_midline, src_midpoint, *_ = self.calc_bin_values(i, j)
        bin_text = f"{src_midline}\n" f"{src_midpoint}"
        azimuths = bin_df.azimuth * DEG2RAD
        offsets = bin_df.offset
        eastings = 0 + offsets * np.cos(azimuths)
        northings = 0 + offsets * np.sin(azimuths)
        cmap = mpl.colormaps.get_cmap("cool")
        norm = colors.Normalize(vmin=0, vmax=max_offset)

        for easting, northing in zip(eastings, northings):
            line_color = cmap(norm(np.sqrt(easting * easting + northing * northing)))
            self.axes[1 + i, 1 + j].plot(
                [0, northing], [0, easting], color=line_color, linewidth=1
            )

        max_offset *= OFFSET_MARGIN
        self.axes[1 + i, 1 + j].set_xlim(-max_offset, max_offset)
        self.axes[1 + i, 1 + j].set_ylim(-max_offset, max_offset)
        self.axes[1 + i, 1 + j].set_aspect("equal")
        self.axes[1 + i, 1 + j].text(
            -max_offset * 0.95,
            -max_offset * 0.95,
            bin_text,
            size=BASE_FONTSIZE,
            color="red",
        )

    def diagram(self):
        return self.plot_diagram(self.plot_spider)


class PlotRose(Plot):
    def __init__(self, bins_df: np.array, offset: float, figsize: tuple[int, int]):
        super().__init__(bins_df)
        self.offset = offset
        self.setup_plot_polar(figsize)

    def __del__(self):
        """destructor to remove all figures as otherwise they accumulate in memory"""
        plt.close("all")

    def plot_rose(self, i: int, j: int) -> None:
        bin_df = self.bins_df[i, j]
        if bin_df.empty:
            return
        src_midline, src_midpoint, *_ = self.calc_bin_values(i, j)
        bin_text = f"{src_midline}\n" f"{src_midpoint}"
        azimuths = np.array(
            [(azimuth + 360 if azimuth < 0 else azimuth) for azimuth in bin_df.azimuth]
        )
        offsets = bin_df.offset

        self.axes[1 + i, 1 + j].text(
            0.02,
            0.02,
            bin_text,
            size=BASE_FONTSIZE,
            color="red",
            transform=self.axes[1 + i][1 + j].transAxes,
            ha="left",
            va="bottom",
        )
        self.axes[1 + i][1 + j].bar(
            azimuths,
            offsets,
            bins=np.arange(0, self.offset, int(self.offset * PLOT_BINS_WIDTH)),
            opening=1.0,
            nsector=NSECTORS,
            edgecolor="white",
        )
        if i == 1 and j == -1:
            self.legend = self.axes[1 + i][1 + j].legend(
                bbox_to_anchor=(LEGEND_X, LEGEND_Y),
            )

    def diagram(self) -> mpl.figure.Figure:
        return self.plot_diagram(self.plot_rose)
