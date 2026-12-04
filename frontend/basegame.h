#pragma once
// The game a ROM is played as. A Black 2 hack with its own game code (IMWE) keeps Black 2's code
// at its addresses (its functions compared with Black 2's, one by one: 30 November 2026), so it
// takes Black 2's function table and the race's Black 2 layouts. Any other code is left as it is.
#include <cstdint>
#include <cstring>
#include <string>

inline std::string BaseGameCode(const std::string& code) { return code == "IMWE" ? "IREO" : code; }
inline void ToBaseGameCode(char* code)
{
    if (!strncmp(code, "IMWE", 4)) memcpy(code, "IREO", 4);
}
inline bool OwnSpeciesOrder(const char* code) { return !strncmp(code, "IMWE", 4); }

// That hack's species by national number, for the relay (pokerace/games.py, SPECIES). Up to
// Genesect they are Black 2's; 650 to 709 are no species (an Egg, props, blanks: 0); from 710 on,
// the later generations' in its own order (matched by name with the national Pokedex).
inline int NationalSpecies(int species)
{
    static const uint16_t later[376] = {
    656, 657, 658, 661, 662, 663, 669, 670, 671, 674, 675, 742, 743, 744, 745, 819, 820, 862, 919, 920,
    921, 922, 923, 928, 929, 930, 980, 690, 691, 751, 752, 767, 768, 833, 834, 846, 847, 938, 939, 960,
    961, 672, 673, 749, 750, 821, 822, 823, 827, 828, 915, 916, 917, 918, 926, 927, 940, 941, 781, 659,
    660, 831, 832, 835, 836, 682, 683, 734, 735, 771, 965, 966, 684, 685, 837, 838, 839, 702, 731, 732,
    733, 736, 737, 738, 843, 844, 872, 873, 932, 933, 934, 667, 668, 694, 695, 924, 925, 759, 760, 650,
    651, 652, 653, 654, 655, 686, 687, 950, 764, 757, 758, 747, 748, 779, 863, 852, 853, 878, 879, 848,
    849, 935, 936, 937, 957, 958, 959, 904, 753, 754, 856, 857, 858, 714, 715, 850, 851, 707, 777, 944,
    945, 969, 970, 903, 859, 860, 861, 962, 948, 949, 692, 693, 829, 830, 870, 845, 871, 677, 678, 942,
    943, 755, 756, 778, 704, 705, 706, 876, 968, 703, 769, 946, 840, 664, 665, 666, 953, 824, 825, 826,
    877, 955, 956, 967, 696, 697, 854, 855, 761, 762, 763, 679, 680, 681, 999, 1000, 954, 739, 740, 766,
    813, 814, 815, 868, 869, 676, 710, 711, 708, 709, 951, 952, 701, 700, 981, 973, 971, 972, 774, 741,
    931, 776, 884, 775, 885, 886, 887, 963, 964, 746, 977, 978, 782, 783, 784, 875, 780, 688, 689, 976,
    712, 713, 841, 842, 983, 975, 883, 882, 902, 897, 717, 786, 892, 698, 699, 890, 788, 719, 1015, 787,
    773, 802, 896, 900, 795, 724, 770, 722, 723, 725, 726, 727, 728, 729, 730, 810, 811, 812, 816, 817,
    818, 906, 907, 908, 909, 910, 911, 912, 913, 914, 716, 791, 792, 888, 889, 998, 1007, 1008, 718, 899,
    979, 901, 785, 801, 1001, 1003, 1004, 794, 793, 865, 1018, 721, 765, 864, 866, 880, 881, 996, 997, 1016,
    905, 982, 807, 974, 1011, 1013, 1019, 796, 797, 798, 799, 803, 804, 805, 806, 808, 809, 893, 898, 947,
    1012, 1017, 789, 790, 800, 984, 985, 986, 987, 988, 989, 1005, 1009, 1020, 1021, 720, 772, 867, 874, 891,
    894, 895, 990, 991, 992, 993, 994, 995, 1002, 1006, 1010, 1014, 1022, 1023, 1024, 1025,
    };
    if (species < 650) return species;
    return species >= 710 && species < 710 + 376 ? later[species - 710] : 0;
}

// The other way: a national number as that hack numbers it (the relay's gifts: an egg, a legend).
// 0 for none.
inline int HackSpecies(int national)
{
    if (national < 650) return national;
    for (int s = 710; s < 710 + 376; s++)
        if (NationalSpecies(s) == national) return s;
    return 0;
}
